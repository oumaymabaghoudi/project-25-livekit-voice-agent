import json

from config import AgentConfig


def test_stable_pipeline_defaults(monkeypatch) -> None:
    for name in (
        "LLM_MODEL",
        "STT_MODEL",
        "STT_LANGUAGE",
        "TTS_MODEL",
        "TTS_VOICE",
        "PREEMPTIVE_TTS",
        "AGENT_EXPRESSIVE",
    ):
        monkeypatch.delenv(name, raising=False)

    config = AgentConfig.from_env()

    assert config.llm_model == "google/gemma-4-31b-it"
    assert config.stt_model == "assemblyai/universal-3-6-pro"
    assert config.tts_model == "fishaudio/s2.1-pro"
    assert config.preemptive_generation_enabled is True
    assert config.preemptive_tts is False
    assert config.expressive is True
    assert config.noise_cancellation_model == "QUAIL_VF_S"


def test_agent_today_override(monkeypatch) -> None:
    monkeypatch.setenv("AGENT_TODAY", "2026-11-11")

    assert AgentConfig.from_env().today == "2026-11-11"


def test_public_config_does_not_expose_secrets(monkeypatch) -> None:
    monkeypatch.setenv("LIVEKIT_API_SECRET", "super-secret-livekit")
    monkeypatch.setenv("N8N_WEBHOOK_SECRET", "super-secret-n8n")
    monkeypatch.setenv("N8N_WEBHOOK_URL", "https://example.test/webhook")

    config = AgentConfig.from_env()
    serialized = json.dumps(config.public_dict())

    assert "super-secret-livekit" not in serialized
    assert "super-secret-n8n" not in serialized
    assert config.public_dict()["n8n_webhook_configured"] is True
