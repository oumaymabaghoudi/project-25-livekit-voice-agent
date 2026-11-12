"""Deterministic state for LiveKit agent simulations.

The production agent talks to the FastAPI backend. During a simulation the
scenario's ``userdata`` seeds an in-memory calendar instead, so tool selection
is still exercised while execution stays reproducible.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date as date_type
from typing import Any

from livekit.agents import SimulationContext

logger = logging.getLogger("simulation")

_STATES: dict[str, SimulationState] = {}


def _normalize_name(value: str) -> str:
    return " ".join(value.split()).casefold()


def _parse_reservation(value: Mapping[str, Any]) -> Reservation | None:
    name = str(value.get("name", "")).strip()
    date = str(value.get("date", "")).strip()
    time = str(value.get("time", "")).strip()
    if not name or not date or not time:
        return None
    return Reservation(name=name, date=date, time=time)


@dataclass(frozen=True)
class Reservation:
    name: str
    date: str
    time: str


@dataclass
class SimulationState:
    today: str
    available: set[tuple[str, str]]
    expected: list[Reservation]
    reserved: list[Reservation] = field(default_factory=list)

    @classmethod
    def from_userdata(cls, userdata: Mapping[str, Any]) -> SimulationState:
        today = str(userdata.get("today") or date_type.today().isoformat())
        available: set[tuple[str, str]] = set()
        for slot in userdata.get("available_slots") or []:
            if not isinstance(slot, Mapping):
                continue
            date = str(slot.get("date", "")).strip()
            time = str(slot.get("time", "")).strip()
            if date and time:
                available.add((date, time))

        expected_state = userdata.get("expected_state") or {}
        expected: list[Reservation] = []
        if isinstance(expected_state, Mapping):
            for item in expected_state.get("reservations") or []:
                if isinstance(item, Mapping):
                    reservation = _parse_reservation(item)
                    if reservation:
                        expected.append(reservation)

        return cls(today=today, available=available, expected=expected)

    def slots_for(self, date: str) -> list[str]:
        return sorted(time for slot_date, time in self.available if slot_date == date)

    def _is_reserved(self, date: str, time: str) -> bool:
        return any(item.date == date and item.time == time for item in self.reserved)

    def check_availability(self, date: str, time: str) -> str:
        if date < self.today:
            return "That date is in the past. Please choose a future date."
        if self._is_reserved(date, time):
            alternatives = self._alternatives(date, time)
            return f"That slot is already booked. {alternatives}"
        if (date, time) not in self.available:
            alternatives = self._alternatives(date, time)
            return f"That slot is not available. {alternatives}"
        return "That slot is available."

    def book(self, name: str, date: str, time: str) -> str:
        clean_name = " ".join(name.split())
        if not clean_name:
            return "Please provide the customer's name before booking."
        if date < self.today:
            return "That date is in the past. Please choose a future date."
        if self._is_reserved(date, time):
            return f"That slot was just taken. {self._alternatives(date, time)}"
        if (date, time) not in self.available:
            return f"That slot is not available. {self._alternatives(date, time)}"

        self.reserved.append(Reservation(name=clean_name, date=date, time=time))
        return f"Reservation confirmed for {clean_name} on {date} at {time}."

    def _alternatives(self, date: str, requested_time: str) -> str:
        times = [time for time in self.slots_for(date) if time != requested_time]
        if not times:
            return f"No other times are available on {date}."
        return f"Available times on {date} are {', '.join(times)}."

    def matches_expected(self) -> bool:
        actual = sorted(
            (_normalize_name(item.name), item.date, item.time) for item in self.reserved
        )
        expected = sorted(
            (_normalize_name(item.name), item.date, item.time) for item in self.expected
        )
        return actual == expected


def register(session_id: str, state: SimulationState) -> None:
    _STATES[session_id] = state


def build_mocks(state: SimulationState) -> dict[str, Any]:
    async def check_slot_availability(date: str, time: str) -> str:
        return state.check_availability(date, time)

    async def book_reservation(name: str, date: str, time: str) -> str:
        return state.book(name, date, time)

    return {
        "check_slot_availability": check_slot_availability,
        "book_reservation": book_reservation,
    }


async def grade_simulation(ctx: SimulationContext) -> None:
    room_name = getattr(getattr(ctx.job_context, "room", None), "name", "")
    state = _STATES.pop(room_name, None)
    if state is None:
        return
    if state.matches_expected():
        logger.info("Simulation final state matched expected reservations")
        return

    logger.warning(
        "Simulation final state mismatch: expected=%s actual=%s",
        state.expected,
        state.reserved,
    )
    ctx.fail(
        "Final reservation state did not match expected_state. "
        f"Expected {state.expected}; got {state.reserved}."
    )
