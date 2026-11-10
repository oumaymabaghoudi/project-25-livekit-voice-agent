import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DB_PATH = Path(__file__).resolve().parent.parent / "reservations.sqlite3"
TIMEZONE = ZoneInfo("Africa/Tunis")
SLOTS = {"09:00", "10:00", "11:00", "14:00", "15:00", "16:00"}


def validate_slot(date: str, time: str) -> str | None:
    try:
        requested = datetime.strptime(
            f"{date} {time}", "%Y-%m-%d %H:%M"
        ).replace(tzinfo=TIMEZONE)
    except ValueError:
        return "Invalid date or time format."

    if time not in SLOTS:
        return "This appointment time is not offered."

    if requested <= datetime.now(TIMEZONE):
        return "This appointment time is in the past."

    return None


def open_db():
    db = sqlite3.connect(DB_PATH)
    db.execute("""
        CREATE TABLE IF NOT EXISTS reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            UNIQUE(date, time)
        )
    """)
    db.commit()
    return db


def check_availability(date: str, time: str) -> str:
    error = validate_slot(date, time)
    if error:
        return error

    with closing(open_db()) as db:
        booked = db.execute(
            "SELECT 1 FROM reservations WHERE date = ? AND time = ?",
            (date, time)
        ).fetchone()

    if booked:
        return f"{date} at {time} is unavailable."

    return f"{date} at {time} is available but not booked."


def create_reservation(name: str, date: str, time: str) -> str:
    error = validate_slot(date, time)
    if error:
        return error

    if not name.strip():
        return "The customer's name is required."

    with closing(open_db()) as db:
        try:
            with db:
                db.execute(
                    """
                    INSERT INTO reservations (customer_name, date, time)
                    VALUES (?, ?, ?)
                    """,
                    (name.strip(), date, time)
                )
        except sqlite3.IntegrityError:
            return "Reservation failed: this slot is already booked."

    return f"Reservation confirmed for {name} on {date} at {time}."