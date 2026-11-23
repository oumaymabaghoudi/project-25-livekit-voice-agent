"""Small async client for the local FastAPI backend.

The voice agent uses this module instead of embedding HTTP details in tool
implementations. It returns structured results and never raises for expected
HTTP failures, so tools can always produce a spoken answer.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any

import aiohttp

logger = logging.getLogger("agent.backend")

DEFAULT_BASE_URL = "http://127.0.0.1:8001"
DEFAULT_TIMEOUT_SECONDS = 5.0


@dataclass(frozen=True)
class BackendResult:
    ok: bool
    status: int
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    code: str = "ok"

    def as_tool_message(self) -> str:
        return self.message


def _base_url(base_url: str | None) -> str:
    return (base_url or DEFAULT_BASE_URL).rstrip("/")


async def _request(
    method: str,
    path: str,
    *,
    base_url: str | None = None,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float | None = None,
) -> BackendResult:
    url = f"{_base_url(base_url)}{path}"
    request_timeout = timeout or DEFAULT_TIMEOUT_SECONDS

    try:
        async with (
            aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=request_timeout)
            ) as client,
            client.request(
                method,
                url,
                params=params,
                json=json_body,
                headers=headers,
            ) as response,
        ):
            raw = await response.text()
            data: dict[str, Any]
            try:
                parsed = json.loads(raw) if raw else {}
                data = parsed if isinstance(parsed, dict) else {"value": parsed}
            except ValueError:
                data = {"raw": raw[:500]}

            message = _message_from_response(response.status, data)
            code = str(data.get("code") or f"http_{response.status}")
            ok = 200 <= response.status < 300

            if not ok:
                logger.warning(
                    "backend request failed method=%s path=%s status=%s code=%s",
                    method,
                    path,
                    response.status,
                    code,
                )

            return BackendResult(
                ok=ok,
                status=response.status,
                message=message,
                data=data,
                code=code,
            )

    except asyncio.TimeoutError:
        logger.warning("backend request timed out method=%s path=%s", method, path)
        return BackendResult(
            False,
            0,
            "The booking service is taking too long to respond. Please try again.",
            code="timeout",
        )
    except aiohttp.ClientError as exc:
        logger.warning(
            "backend connection failed method=%s path=%s error=%s",
            method,
            path,
            type(exc).__name__,
        )
        return BackendResult(
            False,
            0,
            "The booking service is unavailable right now. Please try again.",
            code="unavailable",
        )


def _message_from_response(status: int, data: dict[str, Any]) -> str:
    detail = data.get("detail")
    if isinstance(detail, str) and detail.strip():
        return detail.strip()
    message = data.get("message")
    if isinstance(message, str) and message.strip():
        return message.strip()
    result = data.get("result")
    if isinstance(result, str) and result.strip():
        return result.strip()

    if status == 409:
        return "That appointment slot is already booked."
    if status == 400:
        return "The appointment details were not accepted."
    if status == 401:
        return "The booking service rejected the request."
    if status == 429:
        return "Too many requests. Please wait a moment and try again."
    if status >= 500:
        return "The booking service had a problem. Please try again."
    return "The booking service returned an unexpected response."


async def check_availability(
    date: str,
    time: str,
    *,
    base_url: str | None = None,
    timeout: float | None = None,
) -> BackendResult:
    return await _request(
        "GET",
        "/availability",
        base_url=base_url,
        params={"date": date, "time": time},
        timeout=timeout,
    )


async def create_reservation(
    name: str,
    date: str,
    time: str,
    *,
    session_id: str | None = None,
    base_url: str | None = None,
    timeout: float | None = None,
) -> BackendResult:
    payload: dict[str, Any] = {"name": name, "date": date, "time": time}
    if session_id:
        payload["session_id"] = session_id
    return await _request(
        "POST",
        "/reservations",
        base_url=base_url,
        json_body=payload,
        timeout=timeout,
    )


async def list_reservations(
    *,
    session_id: str | None = None,
    base_url: str | None = None,
    timeout: float | None = None,
) -> list[dict[str, Any]]:
    params = {"session_id": session_id} if session_id else None
    result = await _request(
        "GET",
        "/reservations",
        base_url=base_url,
        params=params,
        timeout=timeout,
    )
    if not result.ok:
        return []
    value = result.data.get("value")
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(result.data, list):
        return [item for item in result.data if isinstance(item, dict)]
    return []


async def post_crm_ticket(
    ticket: dict[str, Any],
    *,
    base_url: str | None = None,
    secret: str | None = None,
    timeout: float | None = None,
) -> BackendResult:
    headers: dict[str, str] = {}
    if secret:
        headers["X-Webhook-Secret"] = secret
    return await _request(
        "POST",
        "/crm/tickets",
        base_url=base_url,
        json_body=ticket,
        headers=headers,
        timeout=timeout,
    )


async def post_webhook(
    url: str,
    payload: dict[str, Any],
    *,
    secret: str | None = None,
    secret_header: str = "X-Webhook-Secret",
    idempotency_key: str | None = None,
    timeout: float = 10.0,
    retries: int = 3,
) -> BackendResult:
    headers = {"Content-Type": "application/json"}
    if secret:
        headers[secret_header] = secret
    if idempotency_key:
        headers["X-Idempotency-Key"] = idempotency_key

    last_result = BackendResult(
        False, 0, "The webhook was not attempted.", code="not_attempted"
    )

    for attempt in range(1, retries + 1):
        try:
            async with (
                aiohttp.ClientSession(
                    timeout=aiohttp.ClientTimeout(total=timeout)
                ) as client,
                client.post(url, json=payload, headers=headers) as response,
            ):
                raw = await response.text()
                try:
                    data = json.loads(raw) if raw else {}
                except ValueError:
                    data = {"raw": raw[:500]}
                ok = 200 <= response.status < 300
                last_result = BackendResult(
                    ok=ok,
                    status=response.status,
                    message=_message_from_response(response.status, data),
                    data=data if isinstance(data, dict) else {},
                    code="ok" if ok else f"http_{response.status}",
                )
                if ok:
                    logger.info(
                        "webhook delivered attempt=%s status=%s",
                        attempt,
                        response.status,
                    )
                    return last_result
                logger.warning(
                    "webhook failed attempt=%s status=%s",
                    attempt,
                    response.status,
                )
        except (asyncio.TimeoutError, aiohttp.ClientError) as exc:
            logger.warning(
                "webhook connection failed attempt=%s error=%s",
                attempt,
                type(exc).__name__,
            )
            last_result = BackendResult(
                False,
                0,
                "The webhook service is unavailable.",
                code="unavailable",
            )

        if attempt < retries:
            await asyncio.sleep(min(2 ** (attempt - 1), 4))

    return last_result
