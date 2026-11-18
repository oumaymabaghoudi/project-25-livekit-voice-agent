"""Per-turn latency instrumentation for the LiveKit voice agent.

Metrics come from ``ChatMessage.metrics`` (a ``MetricsReport``). A user message
carries transcription and end-of-turn delays; the following assistant message
carries LLM time-to-first-token, TTS time-to-first-byte, and end-to-end latency.

The recorder writes one row per completed turn with a session-scoped turn
number, so separate calls never overwrite or renumber each other. It also writes
a JSON summary per session for later analysis and reporting.
"""

from __future__ import annotations

import csv
import json
import logging
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from livekit.agents.llm import ChatMessage

if TYPE_CHECKING:
    from config import AgentConfig

logger = logging.getLogger("agent.latency")

CSV_FIELDS = [
    "turn",
    "timestamp_utc",
    "session_id",
    "config_label",
    "user_item_id",
    "assistant_item_id",
    "stt_transcription_ms",
    "end_of_turn_ms",
    "llm_ttft_ms",
    "llm_ttfs_ms",
    "tts_ttfb_ms",
    "playback_latency_ms",
    "pipeline_ms",
    "total_with_eou_ms",
    "e2e_ms",
    "interrupted",
    "llm_model",
    "stt_model",
    "tts_model",
]

SUMMARY_METRICS = (
    "stt_transcription_ms",
    "end_of_turn_ms",
    "llm_ttft_ms",
    "tts_ttfb_ms",
    "pipeline_ms",
    "total_with_eou_ms",
    "e2e_ms",
)


def _ms(seconds: Any) -> float | None:
    if seconds is None:
        return None
    try:
        return round(float(seconds) * 1000, 1)
    except (TypeError, ValueError):
        return None


def _sum_present(*values: float | None) -> float | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return round(sum(present), 1)


def _stats(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "p95": None,
            "min": None,
            "max": None,
        }
    ordered = sorted(values)
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return {
        "count": len(values),
        "mean": round(statistics.fmean(values), 1),
        "median": round(statistics.median(values), 1),
        "p95": round(ordered[index], 1),
        "min": round(ordered[0], 1),
        "max": round(ordered[-1], 1),
    }


class LatencyRecorder:
    def __init__(
        self,
        *,
        session_id: str,
        config_label: str,
        stt_model: str,
        llm_model: str,
        tts_model: str,
        csv_path: Path | str,
        summaries_path: Path | str,
    ) -> None:
        self.session_id = session_id
        self.config_label = config_label
        self.stt_model = stt_model
        self.llm_model = llm_model
        self.tts_model = tts_model
        self.csv_path = Path(csv_path)
        self.summaries_path = Path(summaries_path)

        self._turn = 0
        self._pending_user: dict[str, Any] | None = None
        self._recorded_assistant_ids: set[str] = set()
        self._turns: list[dict[str, Any]] = []
        self._closed = False

    @classmethod
    def from_config(cls, config: AgentConfig, session_id: str) -> LatencyRecorder:
        return cls(
            session_id=session_id,
            config_label=config.config_label,
            stt_model=config.stt_model,
            llm_model=config.llm_model,
            tts_model=config.tts_model,
            csv_path=config.latency_csv_path,
            summaries_path=config.latency_summaries_path,
        )

    def handle_item_added(self, event: Any) -> None:
        item = getattr(event, "item", None)
        if not isinstance(item, ChatMessage):
            return

        metrics = item.metrics or {}

        if item.role == "user":
            self._pending_user = {
                "item_id": item.id,
                "transcription_delay": metrics.get("transcription_delay"),
                "end_of_turn_delay": metrics.get("end_of_turn_delay"),
            }
            logger.info(
                "STT delay: %s ms | End-of-turn delay: %s ms",
                _ms(metrics.get("transcription_delay")),
                _ms(metrics.get("end_of_turn_delay")),
            )
            return

        if item.role != "assistant":
            return

        e2e = metrics.get("e2e_latency")
        if e2e is None:
            return
        if item.id in self._recorded_assistant_ids:
            return
        self._recorded_assistant_ids.add(item.id)

        user_metrics = self._pending_user or {}
        stt_ms = _ms(user_metrics.get("transcription_delay"))
        eou_ms = _ms(user_metrics.get("end_of_turn_delay"))
        llm_ms = _ms(metrics.get("llm_node_ttft"))
        tts_ms = _ms(metrics.get("tts_node_ttfb"))
        pipeline_ms = _sum_present(stt_ms, llm_ms, tts_ms)
        total_with_eou_ms = _sum_present(eou_ms, pipeline_ms)

        self._turn += 1
        row = {
            "turn": self._turn,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "session_id": self.session_id,
            "config_label": self.config_label,
            "user_item_id": user_metrics.get("item_id", ""),
            "assistant_item_id": item.id,
            "stt_transcription_ms": stt_ms,
            "end_of_turn_ms": eou_ms,
            "llm_ttft_ms": llm_ms,
            "llm_ttfs_ms": _ms(metrics.get("llm_node_ttfs")),
            "tts_ttfb_ms": tts_ms,
            "playback_latency_ms": _ms(metrics.get("playback_latency")),
            "pipeline_ms": pipeline_ms,
            "total_with_eou_ms": total_with_eou_ms,
            "e2e_ms": _ms(e2e),
            "interrupted": bool(item.interrupted),
            "llm_model": self.llm_model,
            "stt_model": self.stt_model,
            "tts_model": self.tts_model,
        }

        self._turns.append(row)
        self._write_row(row)

        logger.info(
            "TURN %s | STT: %s ms | EOU: %s ms | LLM: %s ms | TTS: %s ms | E2E: %s ms",
            row["turn"],
            stt_ms,
            eou_ms,
            llm_ms,
            tts_ms,
            row["e2e_ms"],
        )

        if self._turn == 10:
            e2e_stats = _stats(
                [turn["e2e_ms"] for turn in self._turns if turn["e2e_ms"] is not None]
            )
            logger.info(
                "10-TURN TEST COMPLETE | mean E2E: %s ms | median: %s ms | P95: %s ms",
                e2e_stats["mean"],
                e2e_stats["median"],
                e2e_stats["p95"],
            )

        self._pending_user = None

    def _write_row(self, row: dict[str, Any]) -> None:
        try:
            self.csv_path.parent.mkdir(parents=True, exist_ok=True)
            needs_header = (
                not self.csv_path.exists() or self.csv_path.stat().st_size == 0
            )
            with self.csv_path.open("a", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
                if needs_header:
                    writer.writeheader()
                writer.writerow(row)
        except OSError:
            logger.exception("Failed to append latency row")

    def summary(self) -> dict[str, Any]:
        metrics = {
            name: _stats(
                [turn[name] for turn in self._turns if turn.get(name) is not None]
            )
            for name in SUMMARY_METRICS
        }
        return {
            "session_id": self.session_id,
            "config_label": self.config_label,
            "turns": len(self._turns),
            "metrics": metrics,
        }

    def close(self, reason: str = "unknown") -> dict[str, Any]:
        if self._closed:
            return self.summary()
        self._closed = True

        summary = self.summary()
        record = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "session_id": self.session_id,
            "config_label": self.config_label,
            "close_reason": reason,
            "summary": summary,
        }

        try:
            self.summaries_path.parent.mkdir(parents=True, exist_ok=True)
            with self.summaries_path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            logger.exception("Failed to append latency summary")

        if self._turns:
            logger.info(
                "LATENCY SUMMARY | turns=%s | mean E2E=%s ms | "
                "median E2E=%s ms | P95 E2E=%s ms",
                summary["turns"],
                summary["metrics"]["e2e_ms"]["mean"],
                summary["metrics"]["e2e_ms"]["median"],
                summary["metrics"]["e2e_ms"]["p95"],
            )
        else:
            logger.warning(
                "LATENCY SUMMARY | no completed turns recorded | reason=%s",
                reason,
            )

        return summary
