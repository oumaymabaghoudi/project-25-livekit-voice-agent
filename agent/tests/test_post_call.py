import json
from types import SimpleNamespace

from config import AgentConfig
from post_call import (
    build_payload,
    build_summary,
    extract_tool_calls,
    extract_transcript,
    handle_session_end,
    register_session_state,
    write_artifact,
)


def fake_report():
    call = SimpleNamespace(
        name="book_reservation",
        arguments='{"name": "Ada", "date": "2026-11-12", "time": "10:00"}',
        call_id="call-1",
    )
    output = SimpleNamespace(
        output="Reservation confirmed for Ada.",
        is_error=False,
    )
    event = SimpleNamespace(
        type="function_tools_executed",
        created_at=1002.0,
        zipped=lambda: [(call, output)],
    )
    items = [
        SimpleNamespace(
            type="message",
            role="user",
            text_content="I need an appointment.",
            created_at=1000.0,
        ),
        SimpleNamespace(
            type="function_call",
            role="assistant",
            text_content=None,
            created_at=1001.0,
        ),
        SimpleNamespace(
            type="message",
            role="assistant",
            text_content="What date works for you?",
            created_at=1001.5,
        ),
    ]

    report = SimpleNamespace(
        chat_history=SimpleNamespace(items=items),
        events=[event],
        job_id="job-1",
        room_id="room-id",
        room="room-1",
        agent_name="agent",
        started_at=1000.0,
        timestamp=1060.0,
        duration=60.0,
        sdk_version="1.8.10",
        tags=["demo"],
    )
    report.to_dict = lambda **kwargs: {
        "duration_ms": 60000,
        "user_turns": 1,
        "close_reason": "CR_USER_ENDED",
        "usage": None,
        "errors": {"llm": 0, "stt": 0, "tts": 0},
    }
    return report


def test_extract_transcript_skips_function_calls() -> None:
    transcript = extract_transcript(fake_report())
    assert transcript == [
        {
            "role": "user",
            "text": "I need an appointment.",
            "created_at": "1970-01-01T00:16:40+00:00",
        },
        {
            "role": "assistant",
            "text": "What date works for you?",
            "created_at": "1970-01-01T00:16:41+00:00",
        },
    ]


def test_extract_tool_calls_parses_arguments() -> None:
    calls = extract_tool_calls(fake_report())
    assert calls[0]["name"] == "book_reservation"
    assert calls[0]["arguments"]["name"] == "Ada"
    assert calls[0]["is_error"] is False


def test_build_summary_prefers_confirmed_reservation() -> None:
    transcript = extract_transcript(fake_report())
    summary = build_summary(
        transcript,
        [
            {
                "name": "Ada",
                "date": "2026-11-12",
                "time": "10:00",
            }
        ],
        fake_report(),
    )
    assert "confirmed reservation" in summary
    assert "Ada" in summary


def test_build_summary_without_reservation_mentions_last_request() -> None:
    transcript = extract_transcript(fake_report())
    summary = build_summary(transcript, [], fake_report())
    assert "No reservation was confirmed" in summary
    assert "What date works for you?" not in summary


def test_build_payload_has_idempotency_and_latency() -> None:
    config = AgentConfig.from_env()
    payload = build_payload(
        fake_report(),
        session_id="room-1",
        latency_summary={"turns": 1, "metrics": {}},
        reservations=[],
        config=config,
    )

    assert payload["idempotency_key"] == "room-1:job-1"
    assert payload["event"] == "call.completed"
    assert payload["session_id"] == "room-1"
    assert payload["session"]["duration_ms"] == 60000
    assert payload["latency"]["turns"] == 1
    assert payload["transcript"][0]["role"] == "user"
    assert payload["tool_calls"][0]["name"] == "book_reservation"


async def test_handle_session_end_skips_simulations() -> None:
    called = []
    ctx = SimpleNamespace(
        simulation_context=lambda: object(),
        make_session_report=lambda: called.append("report"),
    )

    await handle_session_end(ctx)

    assert called == []


async def test_handle_session_end_respects_disabled_flag(monkeypatch) -> None:
    monkeypatch.setenv("POST_CALL_ENABLED", "false")
    called = []
    ctx = SimpleNamespace(
        simulation_context=lambda: None,
        room=SimpleNamespace(name="room-disabled"),
        make_session_report=lambda: called.append("report"),
    )

    await handle_session_end(ctx)

    assert called == []


def test_write_artifact_creates_json_file(tmp_path) -> None:
    payload = {
        "session_id": "room/1",
        "summary": "done",
        "transcript": [],
    }
    path = write_artifact(payload, tmp_path)

    assert path is not None
    assert path.name == "room_1.json"
    assert json.loads(path.read_text(encoding="utf-8"))["summary"] == "done"


async def test_handle_session_end_delivers_ticket_and_writes_artifact(
    tmp_path, monkeypatch
) -> None:
    import backend_client
    import post_call

    monkeypatch.setenv("POST_CALL_ENABLED", "true")
    monkeypatch.setenv("POST_CALL_ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("N8N_WEBHOOK_URL", "")

    calls = []

    async def fake_crm_ticket(ticket, **kwargs):
        calls.append(ticket)
        return backend_client.BackendResult(True, 201, "created", {})

    async def fake_reservations(**kwargs):
        return []

    monkeypatch.setattr(post_call, "post_crm_ticket", fake_crm_ticket)
    monkeypatch.setattr(post_call, "list_reservations", fake_reservations)

    config = AgentConfig.from_env()
    recorder = SimpleNamespace(close=lambda reason: {"turns": 0})
    register_session_state("room-e2e", recorder, config)

    ctx = SimpleNamespace(
        simulation_context=lambda: None,
        room=SimpleNamespace(name="room-e2e"),
        job=SimpleNamespace(id="job-e2e"),
        make_session_report=fake_report,
    )

    await handle_session_end(ctx)

    assert len(calls) == 1
    assert calls[0]["idempotency_key"] == "room-e2e:job-1"
    assert calls[0]["source"] == "agent"
    artifacts = list(tmp_path.glob("room-e2e.json"))
    assert len(artifacts) == 1
    assert json.loads(artifacts[0].read_text(encoding="utf-8"))["session_id"] == (
        "room-e2e"
    )
