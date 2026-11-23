"""Post-call automation: build a call report and deliver it to n8n or the CRM.

Delivery is best-effort and idempotent. The agent never blocks the call on a
webhook: the report is written locally first, then sent with retries, then
stored through the backend CRM endpoint as a fallback.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend_client import list_reservations, post_crm_ticket, post_webhook
from config import AgentConfig
from crm_adapter import deliver_to_crm
from latency import LatencyRecorder

logger = logging.getLogger("agent.post_call")

_STATE: dict[str, tuple[LatencyRecorder, AgentConfig]] = {}


@dataclass(frozen=True)
class DeliveryResult:
    channel: str
    ok: bool
    status: int
    message: str


def register_session_state(
    session_id: str, recorder: LatencyRecorder, config: AgentConfig
) -> None:
    _STATE[session_id] = (recorder, config)


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value or "session")
    return cleaned.strip("._")[:120] or "session"


def _iso(timestamp: float | None) -> str | None:
    if timestamp is None:
        return None
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat(
        timespec="seconds"
    )


def extract_transcript(report: Any) -> list[dict[str, Any]]:
    transcript: list[dict[str, Any]] = []
    items = getattr(getattr(report, "chat_history", None), "items", []) or []
    for item in items:
        if getattr(item, "type", None) != "message":
            continue
        text = (getattr(item, "text_content", None) or "").strip()
        if not text:
            continue
        transcript.append(
            {
                "role": getattr(item, "role", "unknown"),
                "text": text,
                "created_at": _iso(getattr(item, "created_at", None)),
            }
        )
    return transcript


def _maybe_json(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return value


def extract_tool_calls(report: Any) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    for event in getattr(report, "events", []) or []:
        if getattr(event, "type", None) != "function_tools_executed":
            continue
        for call, output in event.zipped():
            calls.append(
                {
                    "name": getattr(call, "name", ""),
                    "arguments": _maybe_json(getattr(call, "arguments", {})),
                    "call_id": getattr(call, "call_id", ""),
                    "output": getattr(output, "output", ""),
                    "is_error": bool(getattr(output, "is_error", False)),
                    "created_at": _iso(getattr(event, "created_at", None)),
                }
            )
    return calls


def build_summary(
    transcript: list[dict[str, Any]],
    reservations: list[dict[str, Any]],
    report: Any,
) -> str:
    if reservations:
        booked = "; ".join(
            f"{item.get('name', 'Customer')} on {item.get('date', '?')} "
            f"at {item.get('time', '?')}"
            for item in reservations
        )
        return f"Call ended with a confirmed reservation: {booked}."

    user_messages = [
        item["text"]
        for item in transcript
        if item.get("role") == "user" and item.get("text")
    ]
    duration = getattr(report, "duration", None)
    duration_text = f" Call duration was {int(duration)} seconds." if duration else ""

    if user_messages:
        last_request = user_messages[-1][:220]
        return (
            "No reservation was confirmed during this call."
            f"{duration_text} Caller's last request: {last_request}"
        )

    return f"Call completed with no reservation and no user transcript.{duration_text}"


def build_payload(
    report: Any,
    *,
    session_id: str,
    latency_summary: dict[str, Any] | None,
    reservations: list[dict[str, Any]],
    config: AgentConfig,
) -> dict[str, Any]:
    transcript = extract_transcript(report)
    tool_calls = extract_tool_calls(report)
    serialized = report.to_dict(include_chat_history=False, include_events=False)

    started_at = _iso(getattr(report, "started_at", None))
    ended_at = _iso(getattr(report, "timestamp", None))
    job_id = str(getattr(report, "job_id", "") or "")
    idempotency_key = f"{session_id}:{job_id}" if job_id else session_id

    return {
        "idempotency_key": idempotency_key,
        "event": "call.completed",
        "source": "livekit-agent",
        "session_id": session_id,
        "session": {
            "job_id": job_id,
            "room_id": getattr(report, "room_id", ""),
            "room": getattr(report, "room", session_id),
            "agent_name": getattr(report, "agent_name", "agent"),
            "started_at": started_at,
            "ended_at": ended_at,
            "duration_ms": serialized.get("duration_ms"),
            "user_turns": serialized.get("user_turns", 0),
            "close_reason": serialized.get("close_reason"),
            "sdk_version": getattr(report, "sdk_version", ""),
            "tags": list(getattr(report, "tags", []) or []),
        },
        "summary": build_summary(transcript, reservations, report),
        "transcript": transcript,
        "tool_calls": tool_calls,
        "reservations": reservations,
        "latency": latency_summary,
        "usage": serialized.get("usage"),
        "errors": serialized.get("errors"),
        "agent_config": config.public_dict(),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def write_artifact(payload: dict[str, Any], directory: Path) -> Path | None:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{_safe_name(payload['session_id'])}.json"
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        return path
    except OSError:
        logger.exception("Failed to write post-call artifact")
        return None


async def _mirror_external_crm(payload: dict[str, Any], config: AgentConfig) -> None:
    result = await deliver_to_crm(payload, config)
    if result.configured:
        logger.info(
            "CRM webhook delivery ok=%s status=%s message=%s",
            result.ok,
            result.status,
            result.message,
        )


async def deliver(payload: dict[str, Any], config: AgentConfig) -> DeliveryResult:
    if config.n8n_webhook_url:
        result = await post_webhook(
            config.n8n_webhook_url,
            payload,
            secret=config.n8n_webhook_secret,
            idempotency_key=payload["idempotency_key"],
        )
        if result.ok:
            await _mirror_external_crm(payload, config)
            return DeliveryResult("n8n", True, result.status, result.message)
        logger.warning(
            "n8n delivery failed status=%s code=%s; using backend fallback",
            result.status,
            result.code,
        )

    ticket = {
        "idempotency_key": payload["idempotency_key"],
        "session_id": payload["session_id"],
        "event": payload["event"],
        "summary": payload["summary"],
        "payload": payload,
        "source": "agent",
    }
    result = await post_crm_ticket(
        ticket,
        base_url=config.backend_url,
        secret=config.n8n_webhook_secret,
        timeout=config.backend_timeout_seconds,
    )
    await _mirror_external_crm(payload, config)
    return DeliveryResult(
        "backend",
        result.ok,
        result.status,
        result.message,
    )


async def handle_session_end(ctx: Any) -> None:
    if ctx.simulation_context():
        logger.info("Skipping post-call delivery for simulated session")
        return

    session_id = (
        getattr(getattr(ctx, "room", None), "name", "")
        or getattr(getattr(ctx, "job", None), "id", "")
        or "unknown-session"
    )
    state = _STATE.pop(session_id, None)
    config = state[1] if state else AgentConfig.from_env()
    recorder = state[0] if state else None

    if not config.post_call_enabled:
        logger.info("post-call automation disabled session=%s", session_id)
        return

    latency_summary = recorder.close(reason="session_end") if recorder else None

    try:
        report = ctx.make_session_report()
    except Exception:
        logger.exception("Failed to build session report session=%s", session_id)
        return

    if report is None:
        logger.warning("No session report available session=%s", session_id)
        return

    reservations = await list_reservations(
        session_id=session_id,
        base_url=config.backend_url,
        timeout=config.backend_timeout_seconds,
    )
    payload = build_payload(
        report,
        session_id=session_id,
        latency_summary=latency_summary,
        reservations=reservations,
        config=config,
    )
    artifact = write_artifact(payload, config.post_call_artifact_dir)
    result = await deliver(payload, config)

    logger.info(
        "POST_CALL session=%s turns=%s reservations=%s channel=%s "
        "ok=%s status=%s artifact=%s",
        session_id,
        payload["session"]["user_turns"],
        len(reservations),
        result.channel,
        result.ok,
        result.status,
        artifact.name if artifact else "none",
    )
