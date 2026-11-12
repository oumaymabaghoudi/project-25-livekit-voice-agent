"""SQLite persistence for reservations and post-call CRM tickets.

The module deliberately keeps SQL small and explicit. Every public function
returns structured results instead of raw sqlite rows so the API and the voice
agent can map outcomes to consistent messages.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "reservations.sqlite3"
TIMEZONE = ZoneInfo("Africa/Tunis")
SLOTS = frozenset({"09:00", "10:00", "11:00", "14:00", "15:00", "16:00"})
MAX_NAME_LENGTH = 200

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}$")


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    code: str
    message: str


@dataclass(frozen=True)
class SlotStatus:
    valid: bool
    available: bool
    code: str
    message: str


@dataclass(frozen=True)
class ReservationOutcome:
    ok: bool
    code: str
    message: str
    reservation_id: int | None = None
    created_at: str | None = None


def resolve_db_path(path: Path | str | None = None) -> Path:
    if path is not None:
        return Path(path)
    import os

    env_path = os.getenv("RESERVATIONS_DB_PATH")
    if env_path:
        resolved = Path(env_path).expanduser()
        if not resolved.is_absolute():
            resolved = DEFAULT_DB_PATH.parent / resolved
        return resolved
    return DEFAULT_DB_PATH


def _connect(path: Path | str | None = None) -> sqlite3.Connection:
    db_path = resolve_db_path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA journal_mode = WAL")
    _ensure_schema(db)
    return db


def _ensure_schema(db: sqlite3.Connection) -> None:
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            session_id TEXT,
            created_at TEXT,
            UNIQUE(date, time)
        )
        """
    )

    columns = {row["name"] for row in db.execute("PRAGMA table_info(reservations)")}
    if "session_id" not in columns:
        db.execute("ALTER TABLE reservations ADD COLUMN session_id TEXT")
    if "created_at" not in columns:
        db.execute("ALTER TABLE reservations ADD COLUMN created_at TEXT")

    db.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_reservations_session_id
        ON reservations(session_id)
        """
    )

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS crm_tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            idempotency_key TEXT NOT NULL UNIQUE,
            session_id TEXT NOT NULL,
            event TEXT NOT NULL,
            summary TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'agent',
            created_at TEXT NOT NULL
        )
        """
    )
    db.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_crm_tickets_session_id
        ON crm_tickets(session_id)
        """
    )
    db.commit()


def open_db(path: Path | str | None = None) -> sqlite3.Connection:
    """Open (and initialize) the reservations database."""

    return _connect(path)


def init_db(path: Path | str | None = None) -> None:
    with closing(open_db(path)):
        pass


def validate_slot(date: str, time: str) -> ValidationResult:
    if not _DATE_RE.fullmatch(date or ""):
        return ValidationResult(
            False, "invalid_date", "Date must use YYYY-MM-DD format."
        )
    if not _TIME_RE.fullmatch(time or ""):
        return ValidationResult(False, "invalid_time", "Time must use HH:MM format.")

    try:
        requested = datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M").replace(
            tzinfo=TIMEZONE
        )
    except ValueError:
        return ValidationResult(False, "invalid_date", "Invalid date or time.")

    if time not in SLOTS:
        offered = ", ".join(sorted(SLOTS))
        return ValidationResult(
            False,
            "not_offered",
            f"That time is not offered. Available times are {offered}.",
        )

    if requested <= datetime.now(TIMEZONE):
        return ValidationResult(False, "past", "That appointment time is in the past.")

    return ValidationResult(True, "ok", "The slot is valid.")


def slot_status(date: str, time: str, path: Path | str | None = None) -> SlotStatus:
    validation = validate_slot(date, time)
    if not validation.ok:
        return SlotStatus(False, False, validation.code, validation.message)

    with closing(open_db(path)) as db:
        booked = db.execute(
            "SELECT 1 FROM reservations WHERE date = ? AND time = ?",
            (date, time),
        ).fetchone()

    if booked:
        return SlotStatus(
            True,
            False,
            "booked",
            f"{date} at {time} is already booked.",
        )

    return SlotStatus(
        True,
        True,
        "available",
        f"{date} at {time} is available.",
    )


def check_availability(date: str, time: str, path: Path | str | None = None) -> str:
    """Human-readable availability message used by the voice agent."""

    status = slot_status(date, time, path)
    if status.code == "booked":
        return f"{date} at {time} is unavailable."
    if status.available:
        return f"{date} at {time} is available but not booked."
    return status.message


def create_reservation(
    name: str,
    date: str,
    time: str,
    session_id: str | None = None,
    path: Path | str | None = None,
) -> ReservationOutcome:
    clean_name = " ".join((name or "").split())
    if not clean_name:
        return ReservationOutcome(
            False, "name_required", "The customer's name is required."
        )
    if len(clean_name) > MAX_NAME_LENGTH:
        return ReservationOutcome(
            False,
            "name_too_long",
            f"The customer's name must be at most {MAX_NAME_LENGTH} characters.",
        )

    validation = validate_slot(date, time)
    if not validation.ok:
        return ReservationOutcome(False, validation.code, validation.message)

    created_at = datetime.now(TIMEZONE).isoformat(timespec="seconds")

    with closing(open_db(path)) as db:
        try:
            with db:
                cursor = db.execute(
                    """
                    INSERT INTO reservations
                        (customer_name, date, time, session_id, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (clean_name, date, time, session_id, created_at),
                )
        except sqlite3.IntegrityError:
            return ReservationOutcome(
                False,
                "duplicate",
                "Reservation failed: this slot is already booked.",
            )

    return ReservationOutcome(
        True,
        "confirmed",
        f"Reservation confirmed for {clean_name} on {date} at {time}.",
        reservation_id=int(cursor.lastrowid),
        created_at=created_at,
    )


def list_reservations(
    session_id: str | None = None,
    path: Path | str | None = None,
) -> list[dict[str, Any]]:
    query = """
        SELECT id, customer_name, date, time, session_id, created_at
        FROM reservations
    """
    params: tuple[Any, ...] = ()
    if session_id:
        query += " WHERE session_id = ?"
        params = (session_id,)
    query += " ORDER BY date, time, id"

    with closing(open_db(path)) as db:
        rows = db.execute(query, params).fetchall()

    return [
        {
            "id": row["id"],
            "name": row["customer_name"],
            "date": row["date"],
            "time": row["time"],
            "session_id": row["session_id"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def create_crm_ticket(
    ticket: Mapping[str, Any], path: Path | str | None = None
) -> tuple[bool, dict[str, Any]]:
    """Insert a post-call ticket idempotently.

    Returns ``(created, record)``. Replaying the same idempotency key returns
    ``(False, existing_record)`` instead of creating a duplicate.
    """

    idempotency_key = str(ticket.get("idempotency_key") or "").strip()
    session_id = str(ticket.get("session_id") or "").strip()
    event = str(ticket.get("event") or "call.completed").strip()
    summary = str(ticket.get("summary") or "").strip()
    payload = ticket.get("payload") or {}

    if not idempotency_key:
        raise ValueError("idempotency_key is required")
    if not session_id:
        raise ValueError("session_id is required")
    if not summary:
        summary = "Call completed without a summary."

    created_at = datetime.now(TIMEZONE).isoformat(timespec="seconds")
    payload_json = json.dumps(payload, ensure_ascii=False, sort_keys=True)

    with closing(open_db(path)) as db:
        with db:
            cursor = db.execute(
                """
                INSERT INTO crm_tickets
                    (idempotency_key, session_id, event, summary,
                     payload_json, source, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(idempotency_key) DO NOTHING
                """,
                (
                    idempotency_key,
                    session_id,
                    event,
                    summary,
                    payload_json,
                    str(ticket.get("source") or "agent"),
                    created_at,
                ),
            )
            created = cursor.rowcount == 1

        row = db.execute(
            "SELECT * FROM crm_tickets WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()

    return created, _ticket_row_to_dict(row)


def list_crm_tickets(
    limit: int = 50, path: Path | str | None = None
) -> list[dict[str, Any]]:
    safe_limit = max(1, min(int(limit), 500))
    with closing(open_db(path)) as db:
        rows = db.execute(
            """
            SELECT id, idempotency_key, session_id, event, summary,
                   source, created_at
            FROM crm_tickets
            ORDER BY id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()

    return [
        {
            "id": row["id"],
            "idempotency_key": row["idempotency_key"],
            "session_id": row["session_id"],
            "event": row["event"],
            "summary": row["summary"],
            "source": row["source"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def _ticket_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "idempotency_key": row["idempotency_key"],
        "session_id": row["session_id"],
        "event": row["event"],
        "summary": row["summary"],
        "source": row["source"],
        "created_at": row["created_at"],
    }
