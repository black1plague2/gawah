"""Opt-in dial view through the HTTP/WS interfaces, with an offline ADK runner."""
import base64

import pytest
from fastapi.testclient import TestClient

from server import config
from server.agents import live_agent
from server.main import app
from tests.test_live_ws import live_client  # noqa: F401


def frame(jpeg=b"\xff\xd8\xff\xe0" + bytes(9000)):
    return {"type": "frame", "jpeg_b64": base64.b64encode(jpeg).decode("ascii")}


def sync(ws):
    ws.send_json({"type": "text", "text": "sync"})
    assert ws.receive_json()["type"] == "transcript_in"


def test_frame_without_video_is_rejected(live_client, monkeypatch):
    monkeypatch.delenv("GAWAH_LIVE_VIDEO", raising=False)
    client, runner = live_client
    with client.websocket_connect("/ws/live?station=oven-line") as ws:
        ws.send_json(frame())
        error = ws.receive_json()
        assert error["error"] == "invalid_message"
        assert "Live photos are not available" in error["message"]
    assert not any(r.blob for r in runner.requests)


@pytest.mark.parametrize("during_talk", [False, True])
def test_frame_is_forwarded_as_jpeg_inside_or_outside_talk(live_client, monkeypatch, during_talk):
    monkeypatch.setenv("GAWAH_LIVE_VIDEO", "1")
    client, runner = live_client
    jpeg = b"\xff\xd8" + bytes(153598)  # exactly 150 KiB, larger than the text limit
    with client.websocket_connect("/ws/live?station=oven-line") as ws:
        if during_talk:
            ws.send_json({"type": "activity_start"})
        ws.send_json(frame(jpeg))
        if during_talk:
            ws.send_json({"type": "activity_end"})
        sync(ws)
        images = [r.blob for r in runner.requests if r.blob]
        assert len(images) == 1
        assert images[0].mime_type == "image/jpeg"
        assert images[0].data == jpeg
        assert not any(r.activity_start or r.activity_end for r in runner.requests)


@pytest.mark.parametrize("payload", [frame(b"not jpeg"), frame(b"\xff\xd8" + bytes(153599)),
                                    {"type": "frame", "jpeg_b64": "bad!"},
                                    {"type": "frame", "jpeg_b64": "A" * 400000}])
def test_invalid_frame_is_dropped_non_fatally_and_session_continues(live_client, monkeypatch, payload):
    monkeypatch.setenv("GAWAH_LIVE_VIDEO", "1")
    client, runner = live_client
    with client.websocket_connect("/ws/live?station=oven-line") as ws:
        ws.send_json(payload)
        assert ws.receive_json()["error"] == "invalid_frame"
        ws.send_json(frame())
        sync(ws)
        assert len([r for r in runner.requests if r.blob]) == 1


def test_frames_are_limited_to_two_per_rolling_second(live_client, monkeypatch):
    from server.api import ws_live
    monkeypatch.setenv("GAWAH_LIVE_VIDEO", "1")
    now = [10.0]
    monkeypatch.setattr(ws_live, "monotonic", lambda: now[0], raising=False)
    client, runner = live_client
    with client.websocket_connect("/ws/live?station=oven-line") as ws:
        for _ in range(3):
            ws.send_json(frame())
        sync(ws)
        assert len([r for r in runner.requests if r.blob]) == 2
        now[0] = 10.99
        ws.send_json(frame())
        sync(ws)
        assert len([r for r in runner.requests if r.blob]) == 2
        now[0] = 11.0
        ws.send_json(frame())
        sync(ws)
        assert len([r for r in runner.requests if r.blob]) == 3


@pytest.mark.parametrize("flag,ready,enabled", [(None, True, False), ("0", True, False),
                                              ("1", False, False), ("1", True, True)])
def test_video_config_requires_explicit_flag_and_live_readiness(monkeypatch, flag, ready, enabled):
    monkeypatch.delenv("GAWAH_LIVE_VIDEO", raising=False)
    if flag is not None:
        monkeypatch.setenv("GAWAH_LIVE_VIDEO", flag)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "offline-test")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "global")
    if ready:
        monkeypatch.setattr("google.auth.default", lambda: (object(), "offline-test"))
    with TestClient(app) as client:
        assert client.get("/api/config").json()["engines"]["live"].get("video", False) is enabled


@pytest.mark.parametrize("enabled", [False, True])
def test_video_sessions_opt_into_compression_and_resumption(monkeypatch, enabled):
    monkeypatch.delenv("GAWAH_LIVE_VIDEO", raising=False)
    if enabled:
        monkeypatch.setenv("GAWAH_LIVE_VIDEO", "1")
    run = live_agent.build_run_config(config.STATION)
    if enabled:
        assert run.context_window_compression.sliding_window is not None
        assert run.session_resumption.transparent
    else:
        assert run.context_window_compression is None
        assert run.session_resumption is None


def test_live_prompt_limits_camera_to_guidance(monkeypatch):
    monkeypatch.delenv("GAWAH_LIVE_VIDEO", raising=False)
    assert "camera frames" not in live_agent.build_runner().agent.instruction
    monkeypatch.setenv("GAWAH_LIVE_VIDEO", "1")
    prompt = live_agent.build_runner().agent.instruction
    assert "You may receive camera frames." in prompt
    assert "move closer, or uncover it" in prompt
    assert "Never say a dial number, and never say whether the dial matches" in prompt
    assert "the dial check is done separately" in prompt


def test_go_away_event_closes_socket_cleanly(live_client):
    from google.adk.events import Event
    from google.genai import types
    from starlette.websockets import WebSocketDisconnect
    client, runner = live_client

    async def departing(**kwargs):
        yield Event(go_away=types.LiveServerGoAway(time_left="60s"))
        await __import__("asyncio").Event().wait()

    runner.run_live = departing
    with client.websocket_connect("/ws/live?station=oven-line") as ws:
        with pytest.raises(WebSocketDisconnect) as ended:
            ws.receive_json()
        assert ended.value.code == 1000


def test_live_video_prompt_forbids_numbers_and_verdicts_and_asks_for_short_hindi(monkeypatch):
    monkeypatch.setenv("GAWAH_LIVE_VIDEO", "1")
    prompt = live_agent.build_runner().agent.instruction
    for phrase in ("Never say a dial number", "never say whether the dial matches",
                   "short Hindi sentence", "Never read, repeat, estimate or hint at any number, digit or temperature",
                   "never say the value is right, wrong, high, low, matching or different"):
        assert phrase in prompt, phrase
    assert "आइए" in prompt


def test_demo_phone_iframe_may_use_the_camera():
    from pathlib import Path
    demo = Path(__file__).resolve().parents[1].joinpath("web", "demo.html").read_text(encoding="utf-8")
    assert 'allow="microphone; camera; autoplay"' in demo
