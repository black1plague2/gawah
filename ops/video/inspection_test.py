"""Delivery limits are checked against ffprobe data, not intended render settings."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("video_inspection", Path(__file__).with_name("qa_inspect.py"))
inspection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspection)


def test_main_delivery_requires_audio_and_hard_runtime_limit():
    metadata = {"format": {"duration": "120.04"}, "streams": [
        {"codec_type": "video", "width": 1920, "height": 1080, "codec_name": "h264"}]}
    issues = inspection.delivery_issues(metadata, "main")
    assert "duration 120.040s outside 105–120s" in issues
    assert "audio stream missing" in issues


def test_vertical_teaser_has_its_own_delivery_contract():
    metadata = {"format": {"duration": "25.0"}, "streams": [
        {"codec_type": "video", "width": 1080, "height": 1920, "codec_name": "h264"},
        {"codec_type": "audio", "codec_name": "aac"}]}
    assert inspection.delivery_issues(metadata, "teaser") == []


def test_loudness_flags_clipping_and_off_target_mix():
    assert inspection.loudness_issues({"input_i": "-15.8", "input_tp": "-1.4"}) == []
    assert inspection.loudness_issues({"input_i": "-8.0", "input_tp": "0.1"}) == [
        "integrated loudness -8.0 LUFS outside -17 to -15", "true peak 0.1 dBTP risks clipping"]
