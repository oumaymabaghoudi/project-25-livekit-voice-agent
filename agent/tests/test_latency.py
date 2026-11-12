import csv
import json

from livekit.agents import ConversationItemAddedEvent
from livekit.agents.llm import ChatMessage

from latency import LatencyRecorder


def user_message(item_id: str = "user-1") -> ChatMessage:
    return ChatMessage(
        id=item_id,
        role="user",
        content=["I need an appointment."],
        metrics={
            "transcription_delay": 0.2,
            "end_of_turn_delay": 0.6,
        },
    )


def assistant_message(
    item_id: str = "assistant-1", include_e2e: bool = True
) -> ChatMessage:
    metrics = {
        "llm_node_ttft": 0.4,
        "llm_node_ttfs": 0.45,
        "tts_node_ttfb": 0.5,
        "playback_latency": 0.1,
    }
    if include_e2e:
        metrics["e2e_latency"] = 1.5

    return ChatMessage(
        id=item_id,
        role="assistant",
        content=["What date works for you?"],
        metrics=metrics,
    )


def make_recorder(tmp_path, session_id: str = "room-1") -> LatencyRecorder:
    return LatencyRecorder(
        session_id=session_id,
        config_label="test",
        stt_model="stt",
        llm_model="llm",
        tts_model="tts",
        csv_path=tmp_path / "latency_turns.csv",
        summaries_path=tmp_path / "latency_summaries.jsonl",
    )


def test_records_one_row_per_completed_turn(tmp_path) -> None:
    recorder = make_recorder(tmp_path)

    recorder.handle_item_added(ConversationItemAddedEvent(item=user_message()))
    recorder.handle_item_added(ConversationItemAddedEvent(item=assistant_message()))

    with (tmp_path / "latency_turns.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    assert len(rows) == 1
    row = rows[0]
    assert row["turn"] == "1"
    assert row["session_id"] == "room-1"
    assert row["config_label"] == "test"
    assert row["stt_transcription_ms"] == "200.0"
    assert row["end_of_turn_ms"] == "600.0"
    assert row["llm_ttft_ms"] == "400.0"
    assert row["tts_ttfb_ms"] == "500.0"
    assert row["pipeline_ms"] == "1100.0"
    assert row["total_with_eou_ms"] == "1700.0"
    assert row["e2e_ms"] == "1500.0"
    assert row["interrupted"] == "False"


def test_duplicate_assistant_event_is_ignored(tmp_path) -> None:
    recorder = make_recorder(tmp_path)
    recorder.handle_item_added(ConversationItemAddedEvent(item=user_message()))

    event = ConversationItemAddedEvent(item=assistant_message())
    recorder.handle_item_added(event)
    recorder.handle_item_added(event)

    with (tmp_path / "latency_turns.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    assert len(rows) == 1


def test_assistant_without_e2e_is_ignored(tmp_path) -> None:
    recorder = make_recorder(tmp_path)
    recorder.handle_item_added(
        ConversationItemAddedEvent(item=assistant_message(include_e2e=False))
    )

    assert not (tmp_path / "latency_turns.csv").exists()


def test_turn_numbers_are_session_scoped(tmp_path) -> None:
    first = make_recorder(tmp_path, session_id="room-1")
    second = make_recorder(tmp_path, session_id="room-2")

    for recorder in (first, second):
        recorder.handle_item_added(ConversationItemAddedEvent(item=user_message()))
        recorder.handle_item_added(ConversationItemAddedEvent(item=assistant_message()))

    with (tmp_path / "latency_turns.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    assert [row["turn"] for row in rows] == ["1", "1"]
    assert [row["session_id"] for row in rows] == ["room-1", "room-2"]


def test_close_writes_summary_jsonl(tmp_path) -> None:
    recorder = make_recorder(tmp_path)
    recorder.handle_item_added(ConversationItemAddedEvent(item=user_message()))
    recorder.handle_item_added(ConversationItemAddedEvent(item=assistant_message()))

    summary = recorder.close(reason="test")

    assert summary["turns"] == 1
    assert summary["metrics"]["e2e_ms"]["mean"] == 1500.0

    lines = (
        (tmp_path / "latency_summaries.jsonl").read_text(encoding="utf-8").splitlines()
    )
    assert len(lines) == 1

    record = json.loads(lines[0])
    assert record["session_id"] == "room-1"
    assert record["close_reason"] == "test"
    assert record["summary"]["turns"] == 1
