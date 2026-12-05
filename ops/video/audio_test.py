"""The recorder preserves the actual Live reply, including gaps and streamed chunks."""
import importlib.util
import struct
import wave
from pathlib import Path

spec = importlib.util.spec_from_file_location("video_audio", Path(__file__).with_name("audio.py"))
audio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audio)


def test_live_chunks_are_contiguous_without_overwriting_and_keep_silence(tmp_path):
    path = tmp_path / "live.wav"
    # Chunks can arrive faster than playback. The second must follow the first.
    packets = [(1.0, struct.pack("<hh", 10, 20)), (1.05, struct.pack("<hh", 30, 40)),
               (2.0, struct.pack("<hh", 50, 60))]
    segments = audio.write_live_audio(path, packets, rate=10)
    with wave.open(str(path)) as wav:
        assert wav.getframerate() == 10
        assert struct.unpack("<" + "h" * wav.getnframes(), wav.readframes(wav.getnframes())) == (
            *([0] * 10), 10, 20, 30, 40, *([0] * 6), 50, 60)
    assert segments == [{"at": 1.0, "duration": 0.4}, {"at": 2.0, "duration": 0.2}]


def test_mix_ducks_original_only_during_narration_and_retains_full_ending(tmp_path):
    import pytest
    np = pytest.importorskip("numpy", reason="optional video production dependency")
    original = tmp_path / "original.wav"
    narrator = tmp_path / "narrator.wav"
    for path, count in ((original, 30), (narrator, 10)):
        with wave.open(str(path), "wb") as wav:
            wav.setparams((1, 2, 10, 0, "NONE", "not compressed"))
            wav.writeframes(struct.pack("<" + "h" * count, *([1000] * count)))
    mixed = audio.mix_audio([
        {"file":str(original), "start":0, "source_start":0, "source_end":3, "role":"original"},
        {"file":str(narrator), "start":1, "role":"narrator"},
    ], duration=3, rate=10)
    assert len(mixed) == 30
    assert np.allclose(mixed[:10], 1000/32768)
    assert np.allclose(mixed[10:20], 1220/32768)
    assert np.allclose(mixed[20:], 1000/32768)
