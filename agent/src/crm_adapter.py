"""Optional external CRM webhook mirror for post-call tickets.

SQLite remains the durable ticket store. When ``CRM_WEBHOOK_URL`` is set, the
same idempotent ticket is also forwarded to a generic CRM webhook so a real CRM
can be connected without changing the agent pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

try:  # package import: src.crm_adapter
    from .backend_client import post_webhook
    from .config import AgentConfig
except ImportError:  # script import: --app-dir src
    from backend_client import post_webhook  # type: ignore[no-redef]
    from config import AgentConfig  # type: ignore[no-redef]


@dataclass(frozen=True)
class CrmDeliveryResult:
    configured: bool
    ok: bool
    status: int | None
    message: str


def build_crm_ticket(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "idempotency_key": payload["idempotency_key"],
        "session_id": payload["session_id"],
        "event": payload["event"],
        "summary": payload["summary"],
        "payload": payload,
        "source": "external-crm-adapter",
    }


async def deliver_to_crm(
    payload: dict[str, Any], config: AgentConfig
) -> CrmDeliveryResult:
    if not config.crm_webhook_url:
        return CrmDeliveryResult(False, True, None, "External CRM not configured.")

    result = await post_webhook(
        config.crm_webhook_url,
        build_crm_ticket(payload),
        secret=config.crm_webhook_secret,
        secret_header=config.crm_webhook_header,
        idempotency_key=payload["idempotency_key"],
        timeout=config.crm_webhook_timeout_seconds,
        retries=config.crm_webhook_retries,
    )
    return CrmDeliveryResult(True, result.ok, result.status, result.message)
