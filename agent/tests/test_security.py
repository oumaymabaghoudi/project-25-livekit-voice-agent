import asyncio

import pytest
from fastapi import HTTPException

from config import AgentConfig
from crm_adapter import build_crm_ticket, deliver_to_crm
from rate_limit_store import SqliteRateLimiter
from session_auth import SessionManager


def test_session_manager_signs_and_verifies() -> None:
    manager = SessionManager(secret="test-secret", ttl_seconds=60)

    token = manager.issue()

    assert manager.verify(token) is True
    assert manager.verify(token + "x") is False
    assert manager.verify("not-a-token") is False
    assert manager.verify(None) is False


def test_session_manager_rejects_expired_token(monkeypatch) -> None:
    manager = SessionManager(secret="test-secret", ttl_seconds=10)
    token = manager.issue()

    monkeypatch.setattr("session_auth.time.time", lambda: 10_000_000_000.0)

    assert manager.verify(token) is False


def test_rate_limiter_is_shared_across_instances(tmp_path) -> None:
    path = tmp_path / "limits.sqlite3"
    first = SqliteRateLimiter(path, "token", 2, 60)
    second = SqliteRateLimiter(path, "token", 2, 60)

    first.check("192.0.2.1")
    first.check("192.0.2.1")
    with pytest.raises(HTTPException) as exc:
        first.check("192.0.2.1")
    assert exc.value.status_code == 429

    with pytest.raises(HTTPException) as exc:
        second.check("192.0.2.1")
    assert exc.value.status_code == 429

    second.check("192.0.2.2")


def test_rate_limiter_window_expiry(tmp_path, monkeypatch) -> None:
    path = tmp_path / "limits.sqlite3"
    limiter = SqliteRateLimiter(path, "token", 1, 60)
    clock = {"now": 1_000_000.0}
    monkeypatch.setattr("rate_limit_store.time.time", lambda: clock["now"])

    limiter.check("192.0.2.10")
    with pytest.raises(HTTPException):
        limiter.check("192.0.2.10")

    clock["now"] += 61
    limiter.check("192.0.2.10")


def test_crm_adapter_builds_idempotent_ticket() -> None:
    payload = {
        "idempotency_key": "room-1:job-1",
        "session_id": "room-1",
        "event": "call.completed",
        "summary": "Booked a table.",
    }

    ticket = build_crm_ticket(payload)

    assert ticket["idempotency_key"] == "room-1:job-1"
    assert ticket["source"] == "external-crm-adapter"
    assert ticket["payload"] == payload


def test_crm_adapter_skips_when_not_configured(monkeypatch) -> None:
    monkeypatch.delenv("CRM_WEBHOOK_URL", raising=False)
    config = AgentConfig.from_env()

    result = asyncio.run(
        deliver_to_crm(
            {
                "idempotency_key": "room-1",
                "session_id": "room-1",
                "event": "call.completed",
                "summary": "Done.",
            },
            config,
        )
    )

    assert result.configured is False
    assert result.ok is True
