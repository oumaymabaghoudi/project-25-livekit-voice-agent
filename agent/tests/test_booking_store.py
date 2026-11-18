import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import booking_store as store

TZ = ZoneInfo("Africa/Tunis")


def future_date(days: int = 1) -> str:
    return (datetime.now(TZ).date() + timedelta(days=days)).isoformat()


def past_date(days: int = 1) -> str:
    return (datetime.now(TZ).date() - timedelta(days=days)).isoformat()


def test_relative_db_path_resolves_from_agent_root(monkeypatch) -> None:
    monkeypatch.setenv("RESERVATIONS_DB_PATH", "relative-test.sqlite3")

    assert store.resolve_db_path() == store.DEFAULT_DB_PATH.parent / (
        "relative-test.sqlite3"
    )


def test_validate_slot_accepts_offered_future_slot() -> None:
    result = store.validate_slot(future_date(), "09:00")
    assert result.ok
    assert result.code == "ok"


def test_validate_slot_rejects_bad_formats_and_past() -> None:
    assert store.validate_slot("2026-2-3", "09:00").code == "invalid_date"
    assert store.validate_slot(future_date(), "9:00").code == "invalid_time"
    assert store.validate_slot(future_date(), "12:00").code == "not_offered"
    assert store.validate_slot(past_date(), "09:00").code == "past"


def test_create_reservation_normalizes_name_and_lists(tmp_path) -> None:
    db_path = tmp_path / "reservations.sqlite3"
    date = future_date()

    outcome = store.create_reservation(
        "  Ada   Lovelace ",
        date,
        "09:00",
        session_id="room-1",
        path=db_path,
    )

    assert outcome.ok
    assert outcome.code == "confirmed"
    assert outcome.reservation_id == 1
    assert outcome.created_at

    rows = store.list_reservations(path=db_path)
    assert rows == [
        {
            "id": 1,
            "name": "Ada Lovelace",
            "date": date,
            "time": "09:00",
            "session_id": "room-1",
            "created_at": outcome.created_at,
        }
    ]


def test_duplicate_and_invalid_reservations(tmp_path) -> None:
    db_path = tmp_path / "reservations.sqlite3"
    date = future_date()

    first = store.create_reservation("Ada", date, "10:00", path=db_path)
    second = store.create_reservation("Grace", date, "10:00", path=db_path)
    missing_name = store.create_reservation("   ", date, "11:00", path=db_path)

    assert first.ok
    assert second.code == "duplicate"
    assert missing_name.code == "name_required"
    assert len(store.list_reservations(path=db_path)) == 1


def test_availability_messages(tmp_path) -> None:
    db_path = tmp_path / "reservations.sqlite3"
    date = future_date()

    assert "available but not booked" in store.check_availability(
        date, "14:00", path=db_path
    )

    store.create_reservation("Ada", date, "14:00", path=db_path)
    assert "unavailable" in store.check_availability(date, "14:00", path=db_path)


def test_schema_migration_adds_session_and_created_at(tmp_path) -> None:
    db_path = tmp_path / "old.sqlite3"

    with closing(sqlite3.connect(db_path)) as db:
        db.execute(
            """
            CREATE TABLE reservations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                UNIQUE(date, time)
            )
            """
        )
        db.commit()

    store.init_db(db_path)

    with closing(store.open_db(db_path)) as db:
        columns = {
            row["name"]
            for row in db.execute("PRAGMA table_info(reservations)").fetchall()
        }

    assert {"session_id", "created_at"} <= columns


def test_crm_ticket_is_idempotent(tmp_path) -> None:
    db_path = tmp_path / "reservations.sqlite3"
    ticket = {
        "idempotency_key": "room-1:job-1",
        "session_id": "room-1",
        "event": "call.completed",
        "summary": "Caller booked an appointment.",
        "payload": {"transcript": []},
    }

    created_first, record_first = store.create_crm_ticket(ticket, db_path)
    created_second, record_second = store.create_crm_ticket(ticket, db_path)

    assert created_first is True
    assert created_second is False
    assert record_first["id"] == record_second["id"]
    assert len(store.list_crm_tickets(path=db_path)) == 1
