"""Offline checks at the narration export seam; never contact Google."""
import importlib.util
import io
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest


def load_module():
    spec = importlib.util.spec_from_file_location("narration", Path(__file__).with_name("narration.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_synthesis_keeps_complete_wav_and_uses_selected_voice(tmp_path):
    n = load_module()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(b"\0\0" * 24000)
    calls = []
    part = SimpleNamespace(inline_data=SimpleNamespace(data=buf.getvalue(), mime_type="audio/wav"))
    def generate_content(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])
    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    dst = tmp_path / "speech.wav"
    assert n.synthesize(client, "Haan saves.", dst) == 1.0
    assert dst.read_bytes() == buf.getvalue()
    assert calls[0]["model"] == "gemini-3.8-flash-tts"
    assert calls[0]["config"]["speech_config"]["voice_config"] == {"voice": "Kore"}


def test_missing_audio_is_refused_instead_of_writing_empty_voice(tmp_path):
    n = load_module()
    client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kwargs: SimpleNamespace(candidates=[])))
    with pytest.raises(ValueError, match="complete WAV"):
        n.synthesize(client, "Haan saves.", tmp_path / "speech.wav")
    assert not (tmp_path / "speech.wav").exists()


def test_transcription_diff_reports_missing_spoken_words():
    n = load_module()
    result = n.compare_transcript("The original record stays intact.", "The record stays intact.")
    assert result["differences"] == [{"kind": "delete", "expected": "original", "heard": ""}]

