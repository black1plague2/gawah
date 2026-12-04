"""Engine checks use SDK-shaped transports; no model or credential calls."""
import asyncio
import io
from types import SimpleNamespace as NS
import wave

import pytest
from google.genai import types

from tools.noise_bench.engines import EngineUnavailable, GeminiFlash, GeminiLive


def test_flash_sends_a_wav_and_returns_verbatim_text():
    seen = {}

    def generate_content(**kwargs):
        seen.update(kwargs)
        return NS(text=" Batch fourteen. ")

    engine = GeminiFlash(client=NS(models=NS(generate_content=generate_content)))
    assert engine.transcribe(b"\x01\x00" * 320, "hi") == "Batch fourteen."
    audio = seen["contents"][1].inline_data
    assert audio.mime_type == "audio/wav"
    with wave.open(io.BytesIO(audio.data), "rb") as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (16000, 1, 2)
        assert wav.readframes(320) == b"\x01\x00" * 320
    assert seen["config"].http_options.retry_options.attempts == 1
    assert engine.latency_s is None


class LiveTransport:
    def __init__(self, messages):
        self.messages = messages
        self.sent = []
        self.ended = None
        self.config = None

    def connect(self, **kwargs):
        self.config = kwargs["config"]
        return self

    async def __aenter__(self):
        self.ended = asyncio.Event()
        return self

    async def __aexit__(self, *_):
        pass

    async def send_realtime_input(self, **kwargs):
        self.sent.append(kwargs)
        if "activity_end" in kwargs:
            self.ended.set()

    async def receive(self):
        await self.ended.wait()
        messages, self.messages = self.messages, []
        for message in messages:
            yield types.LiveServerMessage(server_content=message)
        if not messages:
            await asyncio.sleep(1)


def test_live_waits_for_final_input_transcript_after_model_turn():
    transport = LiveTransport([
        {"input_transcription": {"text": "Batch "}},
        {"turn_complete": True},
        {"input_transcription": {"text": "fourteen", "finished": True}},
    ])
    client = NS(aio=NS(live=transport))
    engine = GeminiLive(client=client, timeout_s=2)
    assert engine.transcribe(b"\x00\x00" * 320, "hi") == "Batch fourteen"
    assert 0 <= engine.latency_s < 1
    assert "activity_start" in transport.sent[0]
    assert "activity_end" in transport.sent[-1]
    assert transport.sent[1]["audio"].mime_type == "audio/pcm;rate=16000"
    assert transport.config.realtime_input_config.automatic_activity_detection.disabled
    assert transport.config.response_modalities == [types.Modality.AUDIO]


def test_live_distinguishes_empty_final_transcript_from_missing_result():
    transport = LiveTransport([{"input_transcription": {"text": "", "finished": True}}])
    engine = GeminiLive(client=NS(aio=NS(live=transport)), timeout_s=2)
    assert engine.transcribe(b"\x00\x00" * 320, "hi") == ""


def test_flash_rejects_missing_response_instead_of_scoring_it_as_silence():
    engine = GeminiFlash(client=NS(models=NS(generate_content=lambda **kw: NS(text=None))))
    with pytest.raises(RuntimeError, match="no transcript"):
        engine.transcribe(b"\x00\x00" * 320, "hi")


def test_live_rejects_global_location_before_creating_a_client(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "global")
    monkeypatch.delenv("GAWAH_GEMINI_LOCATION", raising=False)
    with pytest.raises(EngineUnavailable, match="regional"):
        GeminiLive()


def test_live_times_out_when_no_final_input_transcript_arrives():
    transport = LiveTransport([{"turn_complete": True}])
    engine = GeminiLive(client=NS(aio=NS(live=transport)), timeout_s=0.05)
    with pytest.raises(TimeoutError):
        engine.transcribe(b"\x00\x00" * 320, "hi")


@pytest.mark.parametrize("name", ["GOOGLE_API_KEY", "GEMINI_API_KEY"])
def test_key_environment_presence_is_rejected_without_reading_its_value(monkeypatch, name):
    monkeypatch.setenv(name, "test-only")
    with pytest.raises(EngineUnavailable, match="Vertex ADC"):
        GeminiFlash()


def test_live_finalizes_after_turn_complete_when_service_never_sets_finished():
    transport = LiveTransport([
        {"input_transcription": {"text": "Batch "}},
        {"input_transcription": {"text": "fourteen"}},
        {"turn_complete": True},
    ])
    engine = GeminiLive(client=NS(aio=NS(live=transport)), timeout_s=5, grace_s=0.05)
    assert engine.transcribe(b"\x00\x00" * 320, "hi") == "Batch fourteen"
    assert 0 <= engine.latency_s < 1
