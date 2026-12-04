"""Live configuration uses installed SDK types without contacting Google."""
from server import config
from server.agents import live_agent


def test_push_to_talk_config_keeps_hindi_audio_and_session_continuity(monkeypatch):
    monkeypatch.setenv("GAWAH_LIVE_VIDEO", "1")
    run = live_agent.build_run_config(config.STATION, "hi")
    assert run.response_modalities == ["AUDIO"]
    assert run.speech_config.language_code == "hi-IN"
    assert run.realtime_input_config.automatic_activity_detection.disabled
    assert run.input_audio_transcription.custom_vocabulary
    assert config.STATION["machines"][0]["name"] in run.input_audio_transcription.custom_vocabulary
    assert len(run.input_audio_transcription.custom_vocabulary) <= 100
    assert run.output_audio_transcription is not None
    assert run.session_resumption.transparent
    assert run.context_window_compression.sliding_window is not None
    assert run.tool_thread_pool_config is None


def test_live_location_is_independent_from_general_google_location(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "global")
    monkeypatch.delenv("GAWAH_LIVE_LOCATION", raising=False)
    model = live_agent.live_model()
    assert model.model == "gemini-3.8-live"
    assert model.client_kwargs["location"] == "us-central1"
    monkeypatch.setenv("GAWAH_LIVE_LOCATION", "asia-south1")
    monkeypatch.setenv("GAWAH_LIVE_MODEL", "gemini-live-2.5-flash-native-audio")
    assert live_agent.live_model().client_kwargs["location"] == "asia-south1"
    assert live_agent.live_model().model == "gemini-live-2.5-flash-native-audio"
    assert __import__("os").environ["GOOGLE_CLOUD_LOCATION"] == "global"


def test_live_tools_request_nonblocking_idle_responses():
    from google.genai import types
    runner = live_agent.build_runner()
    assert len(runner.agent.tools) == 6
    for tool in runner.agent.tools:
        assert tool.behavior == types.Behavior.NON_BLOCKING
        assert tool.response_scheduling == types.FunctionResponseScheduling.WHEN_IDLE
