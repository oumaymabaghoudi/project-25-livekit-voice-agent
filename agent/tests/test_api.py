from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

TZ = ZoneInfo("Africa/Tunis")


def future_date(days: int = 1) -> str:
    return (datetime.now(TZ).date() + timedelta(days=days)).isoformat()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RESERVATIONS_DB_PATH", str(tmp_path / "api.sqlite3"))
    monkeypatch.setenv("N8N_WEBHOOK_SECRET", "test-secret")
    monkeypatch.setenv("LIVEKIT_API_KEY", "lk-key")
    monkeypatch.setenv(
        "LIVEKIT_API_SECRET",
        "lk-secret-0123456789abcdef0123456789abcdef",
    )
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")

    import api

    app = api.create_app()
    with TestClient(app) as test_client:
        yield test_client


def test_api_config_resolves_relative_db_path(monkeypatch) -> None:
    monkeypatch.setenv("RESERVATIONS_DB_PATH", "relative-api.sqlite3")

    import config

    assert config.ApiConfig.from_env().reservations_db_path == (
        config.PROJECT_ROOT / "relative-api.sqlite3"
    )


def test_health(client) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "ok"


def test_availability_is_available_then_booked(client) -> None:
    date = future_date()

    available = client.get("/availability", params={"date": date, "time": "09:00"})
    assert available.status_code == 200
    assert available.json()["available"] is True

    created = client.post(
        "/reservations",
        json={"name": "Ada", "date": date, "time": "09:00"},
    )
    assert created.status_code == 201

    booked = client.get("/availability", params={"date": date, "time": "09:00"})
    assert booked.status_code == 200
    assert booked.json()["available"] is False


def test_availability_rejects_invalid_input(client) -> None:
    response = client.get(
        "/availability",
        params={"date": "2026-2-3", "time": "09:00"},
    )
    assert response.status_code == 400
    assert "YYYY-MM-DD" in response.json()["detail"]


def test_create_reservation_and_duplicate(client) -> None:
    date = future_date()
    payload = {
        "name": "Ada Lovelace",
        "date": date,
        "time": "10:00",
        "session_id": "room-1",
    }

    created = client.post("/reservations", json=payload)
    assert created.status_code == 201
    body = created.json()
    assert body["message"].startswith("Reservation confirmed")
    assert body["reservation"]["session_id"] == "room-1"
    assert body["reservation"]["id"] == 1

    duplicate = client.post(
        "/reservations",
        json={**payload, "name": "Grace Hopper"},
    )
    assert duplicate.status_code == 409
    assert "already booked" in duplicate.json()["detail"]

    listed = client.get("/reservations")
    assert listed.status_code == 200
    assert listed.json()[0]["name"] == "Ada Lovelace"


def test_create_reservation_validation_error_is_400(client) -> None:
    response = client.post(
        "/reservations",
        json={"name": "", "date": future_date(), "time": "10:00"},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


def test_crm_ticket_requires_secret_and_is_idempotent(client) -> None:
    ticket = {
        "idempotency_key": "room-1:job-1",
        "session_id": "room-1",
        "event": "call.completed",
        "summary": "Caller booked an appointment.",
        "payload": {"transcript": []},
    }

    missing_secret = client.post("/crm/tickets", json=ticket)
    assert missing_secret.status_code == 401

    created = client.post(
        "/crm/tickets",
        json=ticket,
        headers={"X-Webhook-Secret": "test-secret"},
    )
    assert created.status_code == 201
    assert created.json()["created"] is True

    replayed = client.post(
        "/crm/tickets",
        json=ticket,
        headers={"X-Webhook-Secret": "test-secret"},
    )
    assert replayed.status_code == 200
    assert replayed.json()["created"] is False

    listed = client.get(
        "/crm/tickets",
        headers={"X-Webhook-Secret": "test-secret"},
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    invalid_limit = client.get(
        "/crm/tickets",
        params={"limit": 0},
        headers={"X-Webhook-Secret": "test-secret"},
    )
    assert invalid_limit.status_code == 400
    assert invalid_limit.json()["code"] == "validation_error"


def test_token_returns_livekit_credentials(client) -> None:
    response = client.post("/token")
    assert response.status_code == 201
    body = response.json()
    assert body["server_url"] == "wss://example.livekit.cloud"
    assert body["participant_token"].count(".") == 2
    assert body["room_name"].startswith("reservation-")
    assert "lk-secret" not in body["participant_token"]


def test_cors_allows_frontend_origin(client) -> None:
    response = client.options(
        "/reservations",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ("http://localhost:5173")


@pytest.fixture()
def auth_client(tmp_path, monkeypatch):
    monkeypatch.setenv("RESERVATIONS_DB_PATH", str(tmp_path / "auth.sqlite3"))
    monkeypatch.setenv("RATE_LIMIT_DB_PATH", str(tmp_path / "auth-limits.sqlite3"))
    monkeypatch.setenv("DEMO_PASSPHRASE", "demo-pass")
    monkeypatch.setenv("SESSION_SECRET", "stable-test-secret")
    monkeypatch.setenv("N8N_WEBHOOK_SECRET", "test-secret")
    monkeypatch.setenv("LIVEKIT_API_KEY", "lk-key")
    monkeypatch.setenv(
        "LIVEKIT_API_SECRET",
        "lk-secret-0123456789abcdef0123456789abcdef",
    )
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")

    import api

    with TestClient(api.create_app()) as test_client:
        yield test_client


def test_session_endpoint_reports_auth_disabled(client) -> None:
    response = client.get("/session")

    assert response.status_code == 200
    assert response.json() == {"auth_required": False, "authenticated": True}


def test_login_is_required_for_token(auth_client) -> None:
    status = auth_client.get("/session")
    assert status.json() == {"auth_required": True, "authenticated": False}

    denied = auth_client.post("/token")
    assert denied.status_code == 401

    wrong = auth_client.post("/session", json={"passphrase": "wrong"})
    assert wrong.status_code == 401

    login = auth_client.post("/session", json={"passphrase": "demo-pass"})
    assert login.status_code == 200
    assert "project25_session" in auth_client.cookies

    allowed = auth_client.post("/token")
    assert allowed.status_code == 201

    logout = auth_client.post("/logout")
    assert logout.status_code == 200
    assert auth_client.post("/token").status_code == 401


def test_rate_limits_are_shared_across_app_instances(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_DB_PATH", str(tmp_path / "shared.sqlite3"))
    monkeypatch.setenv("TOKEN_RATE_LIMIT", "2")
    monkeypatch.setenv("RESERVATIONS_DB_PATH", str(tmp_path / "shared-api.sqlite3"))
    monkeypatch.setenv("LIVEKIT_API_KEY", "lk-key")
    monkeypatch.setenv(
        "LIVEKIT_API_SECRET",
        "lk-secret-0123456789abcdef0123456789abcdef",
    )
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")

    import api

    with TestClient(api.create_app()) as first:
        assert first.post("/token").status_code == 201
        assert first.post("/token").status_code == 201
        assert first.post("/token").status_code == 429

    with TestClient(api.create_app()) as second:
        assert second.post("/token").status_code == 429
