import asyncio
from types import SimpleNamespace

import simulation
from simulation import SimulationState


def make_state(**overrides):
    userdata = {
        "today": "2026-11-11",
        "available_slots": [
            {"date": "2027-06-15", "time": "10:00"},
            {"date": "2027-06-15", "time": "14:00"},
        ],
        "expected_state": {
            "reservations": [
                {
                    "name": "Jordan Reyes",
                    "date": "2027-06-15",
                    "time": "10:00",
                }
            ]
        },
    }
    userdata.update(overrides)
    return SimulationState.from_userdata(userdata)


def test_available_slot_is_booked():
    state = make_state()

    assert state.check_availability("2027-06-15", "10:00") == (
        "That slot is available."
    )
    message = state.book("Jordan Reyes", "2027-06-15", "10:00")

    assert "confirmed" in message
    assert state.matches_expected()


def test_unavailable_slot_lists_alternatives():
    state = make_state()

    message = state.check_availability("2027-06-15", "09:00")

    assert "not available" in message
    assert "10:00" in message
    assert "14:00" in message


def test_past_date_is_rejected():
    state = make_state()

    message = state.check_availability("2020-01-01", "10:00")

    assert "past" in message


def test_booking_twice_is_rejected():
    state = make_state()
    state.book("Jordan Reyes", "2027-06-15", "10:00")

    message = state.book("Jordan Reyes", "2027-06-15", "10:00")

    assert "just taken" in message


def test_expected_state_mismatch_is_detected():
    state = make_state()
    state.book("Someone Else", "2027-06-15", "10:00")

    assert not state.matches_expected()


def test_empty_expected_state_requires_no_booking():
    state = make_state(expected_state={"reservations": []})

    assert state.matches_expected()
    state.book("Jordan Reyes", "2027-06-15", "10:00")
    assert not state.matches_expected()


def test_grade_simulation_accepts_matching_state():
    state = make_state()
    state.book("Jordan Reyes", "2027-06-15", "10:00")
    simulation.register("room-ok", state)
    failures = []
    ctx = SimpleNamespace(
        job_context=SimpleNamespace(room=SimpleNamespace(name="room-ok")),
        fail=failures.append,
    )

    asyncio.run(simulation.grade_simulation(ctx))

    assert failures == []


def test_grade_simulation_fails_on_mismatch():
    state = make_state()
    state.book("Someone Else", "2027-06-15", "10:00")
    simulation.register("room-bad", state)
    failures = []
    ctx = SimpleNamespace(
        job_context=SimpleNamespace(room=SimpleNamespace(name="room-bad")),
        fail=failures.append,
    )

    asyncio.run(simulation.grade_simulation(ctx))

    assert len(failures) == 1
    assert "did not match" in failures[0]
