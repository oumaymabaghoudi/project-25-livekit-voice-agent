"""Configuration shared by the voice agent and the FastAPI backend.

All values are read from the environment at call time so that tests can
monkeypatch them without reloading modules. Secrets are never logged.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_GENERATED_SESSION_SECRET = secrets.token_urlsafe(32)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_path(name: str, default: Path) -> Path:
    raw = os.getenv(name)
    if not raw:
        return default
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def _env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.getenv(name)
    if raw is None:
        return default
    return tuple(item.strip() for item in raw.split(",") if item.strip())


@dataclass(frozen=True)
class AgentConfig:
    """Stable voice pipeline configuration.

    Defaults mirror the last known-good pipeline (commit d1992d7). The only
    intentionally new default is ``preemptive_tts=False``, which restores the
    SDK default and avoids fragmented audio.
    """

    llm_model: str
    stt_model: str
    stt_language: str
    tts_model: str
    tts_voice: str
    stt_keyterms: tuple[str, ...]
    config_label: str
    preemptive_generation_enabled: bool
    preemptive_tts: bool
    expressive: bool
    noise_cancellation_model: str
    latency_csv_path: Path
    latency_summaries_path: Path
    backend_url: str
    backend_timeout_seconds: float
    n8n_webhook_url: str | None
    n8n_webhook_secret: str | None
    crm_webhook_url: str | None
    crm_webhook_secret: str | None
    crm_webhook_header: str
    crm_webhook_timeout_seconds: float
    crm_webhook_retries: int
    post_call_enabled: bool
    post_call_artifact_dir: Path
    today: str | None

    @classmethod
    def from_env(cls) -> AgentConfig:
        return cls(
            llm_model=os.getenv("LLM_MODEL", "google/gemma-4-31b-it"),
            stt_model=os.getenv("STT_MODEL", "assemblyai/universal-3-6-pro"),
            stt_language=os.getenv("STT_LANGUAGE", "en"),
            tts_model=os.getenv("TTS_MODEL", "fishaudio/s2.1-pro"),
            tts_voice=os.getenv("TTS_VOICE", "fa4c9eb3dccc4806b382b40d61c6b10a"),
            stt_keyterms=_env_list("STT_KEYTERMS", ("LiveKit",)),
            config_label=os.getenv("AGENT_CONFIG_LABEL", "baseline-stable"),
            preemptive_generation_enabled=_env_bool(
                "PREEMPTIVE_GENERATION_ENABLED", True
            ),
            preemptive_tts=_env_bool("PREEMPTIVE_TTS", False),
            expressive=_env_bool("AGENT_EXPRESSIVE", True),
            noise_cancellation_model=os.getenv(
                "NOISE_CANCELLATION_MODEL", "QUAIL_VF_S"
            ),
            latency_csv_path=_env_path(
                "LATENCY_CSV_PATH", PROJECT_ROOT / "latency_turns.csv"
            ),
            latency_summaries_path=_env_path(
                "LATENCY_SUMMARIES_PATH",
                PROJECT_ROOT / "latency_summaries.jsonl",
            ),
            backend_url=os.getenv("BACKEND_URL", "http://127.0.0.1:8001").rstrip("/"),
            backend_timeout_seconds=_env_float("BACKEND_TIMEOUT_SECONDS", 5.0),
            n8n_webhook_url=os.getenv("N8N_WEBHOOK_URL") or None,
            n8n_webhook_secret=os.getenv("N8N_WEBHOOK_SECRET") or None,
            crm_webhook_url=os.getenv("CRM_WEBHOOK_URL") or None,
            crm_webhook_secret=os.getenv("CRM_WEBHOOK_SECRET") or None,
            crm_webhook_header=os.getenv("CRM_WEBHOOK_HEADER", "X-Webhook-Secret"),
            crm_webhook_timeout_seconds=_env_float("CRM_WEBHOOK_TIMEOUT_SECONDS", 10.0),
            crm_webhook_retries=max(1, _env_int("CRM_WEBHOOK_RETRIES", 3)),
            post_call_enabled=_env_bool("POST_CALL_ENABLED", True),
            post_call_artifact_dir=_env_path(
                "POST_CALL_ARTIFACT_DIR", PROJECT_ROOT / "post_call_artifacts"
            ),
            today=os.getenv("AGENT_TODAY") or None,
        )

    def public_dict(self) -> dict[str, object]:
        """Return non-secret configuration for logs and API responses."""

        return {
            "config_label": self.config_label,
            "llm_model": self.llm_model,
            "stt_model": self.stt_model,
            "stt_language": self.stt_language,
            "tts_model": self.tts_model,
            "tts_voice": self.tts_voice,
            "preemptive_generation_enabled": (self.preemptive_generation_enabled),
            "preemptive_tts": self.preemptive_tts,
            "expressive": self.expressive,
            "noise_cancellation_model": self.noise_cancellation_model,
            "backend_url": self.backend_url,
            "post_call_enabled": self.post_call_enabled,
            "n8n_webhook_configured": bool(self.n8n_webhook_url),
            "crm_webhook_configured": bool(self.crm_webhook_url),
        }


@dataclass(frozen=True)
class ApiConfig:
    """Backend configuration that does not require the voice pipeline."""

    allowed_origins: tuple[str, ...]
    token_ttl_seconds: int
    webhook_secret: str | None
    reservations_db_path: Path | None
    rate_limit_db_path: Path
    token_rate_limit: int
    booking_rate_limit: int
    crm_rate_limit: int
    rate_limit_window_seconds: float
    demo_passphrase: str | None
    session_secret: str
    session_ttl_seconds: int
    session_cookie_secure: bool

    @classmethod
    def from_env(cls) -> ApiConfig:
        raw_db_path = os.getenv("RESERVATIONS_DB_PATH")
        db_path = None
        if raw_db_path:
            db_path = Path(raw_db_path).expanduser()
            if not db_path.is_absolute():
                db_path = PROJECT_ROOT / db_path
        return cls(
            allowed_origins=_env_list(
                "ALLOWED_ORIGINS",
                (
                    "http://localhost:5173",
                    "http://127.0.0.1:5173",
                ),
            ),
            token_ttl_seconds=_env_int("TOKEN_TTL_SECONDS", 3600),
            webhook_secret=os.getenv("N8N_WEBHOOK_SECRET") or None,
            reservations_db_path=db_path,
            rate_limit_db_path=_env_path(
                "RATE_LIMIT_DB_PATH", PROJECT_ROOT / "rate_limits.sqlite3"
            ),
            token_rate_limit=max(1, _env_int("TOKEN_RATE_LIMIT", 60)),
            booking_rate_limit=max(1, _env_int("BOOKING_RATE_LIMIT", 120)),
            crm_rate_limit=max(1, _env_int("CRM_RATE_LIMIT", 120)),
            rate_limit_window_seconds=max(
                1.0, _env_float("RATE_LIMIT_WINDOW_SECONDS", 60.0)
            ),
            demo_passphrase=os.getenv("DEMO_PASSPHRASE") or None,
            session_secret=os.getenv("SESSION_SECRET") or _GENERATED_SESSION_SECRET,
            session_ttl_seconds=max(60, _env_int("SESSION_TTL_SECONDS", 8 * 60 * 60)),
            session_cookie_secure=_env_bool("SESSION_COOKIE_SECURE", False),
        )
