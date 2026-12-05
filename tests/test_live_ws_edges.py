"""Protocol-violation, capacity and failure paths of the Live socket, all offline."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.adk.events import Event
from google.adk.live.live_request_queue import LiveRequestQueue
from google.genai import types

from server import config
from server.agents import live_agent, tools
from server.api import ws_live
from server.domain import live_protocol as protocol
from server.main import app
from tests.test_live_ws import EchoRunner, live_client  # noqa: F401

URL = "/ws/live?station=oven-line&lang=hi"


def expect_invalid(client, send):
    with client.websocket_connect(URL) as ws:
        send(ws)
        assert ws.receive_json()["error"] == "invalid_message"


@pytest.mark.parametrize("size", [0, 638, 641, 1282, 4000])
def test_audio_with_a_bad_size_inside_a_talk_is_refused(live_client, size):
    def send(ws):
        ws.send_json({"type": "activity_start"})
        ws.send_bytes(bytes(size))
    expect_invalid(live_client[0], send)


def test_audio_outside_a_talk_is_refused(live_client):
    expect_invalid(live_client[0], lambda ws: ws.send_bytes(bytes(640)))


def test_second_activity_start_is_refused(live_client):
    def send(ws):
        ws.send_json({"type": "activity_start"})
        ws.send_json({"type": "activity_start"})
    expect_invalid(live_client[0], send)


def test_activity_end_without_start_is_refused(live_client):
    expect_invalid(live_client[0], lambda ws: ws.send_json({"type": "activity_end"}))


def test_text_during_a_talk_is_refused(live_client):
    def send(ws):
        ws.send_json({"type": "activity_start"})
        ws.send_json({"type": "text", "text": "haan"})
    expect_invalid(live_client[0], send)


def test_oversized_text_message_is_refused(live_client):
    expect_invalid(live_client[0], lambda ws: ws.send_text(json.dumps({"type": "text", "text": "a" * 9000})))


def test_gigantic_message_is_refused(live_client):
    expect_invalid(live_client[0], lambda ws: ws.send_text(" " * (ws_live.MAX_FRAME_MESSAGE + 1)))


def test_garbage_json_is_refused(live_client):
    expect_invalid(live_client[0], lambda ws: ws.send_text("{not json"))


def test_unknown_station_and_language_are_refused(live_client):
    client, _ = live_client
    for query in ("station=nowhere&lang=hi", "station=oven-line&lang=xx"):
        with client.websocket_connect("/ws/live?" + query) as ws:
            assert ws.receive_json()["error"] == "invalid_message"


def test_unconfigured_live_says_so_and_no_session_is_left(monkeypatch):
    monkeypatch.setattr(live_agent, "vertex_ready", lambda: False)
    tools._sessions.clear()
    with TestClient(app) as client, client.websocket_connect(URL) as ws:
        assert ws.receive_json()["error"] == "not_configured"
    assert tools._sessions == {}


def test_a_full_house_is_told_busy_and_the_counter_is_untouched(live_client, monkeypatch):
    client, _ = live_client
    monkeypatch.setattr(ws_live, "_active", ws_live.MAX_SESSIONS)
    with client.websocket_connect(URL) as ws:
        assert ws.receive_json()["error"] == "busy"
    assert ws_live._active == ws_live.MAX_SESSIONS


def test_counter_is_released_after_a_failed_session(live_client):
    client, _ = live_client
    before = ws_live._active
    expect_invalid(client, lambda ws: ws.send_bytes(bytes(640)))
    assert ws_live._active == before


def test_session_timeout_is_reported_and_cleaned_up(live_client, monkeypatch):
    client, runner = live_client
    monkeypatch.setattr(ws_live, "SESSION_TIMEOUT", 0.2)
    tools._sessions.clear()
    with client.websocket_connect(URL) as ws:
        assert ws.receive_json()["error"] == "timeout"
    assert tools._sessions == {} and runner.stopped


def test_provider_error_event_becomes_a_fixed_message_without_details(live_client):
    client, runner = live_client

    async def failing(*, user_id, session_id, live_request_queue, run_config):
        await live_request_queue.get()
        yield Event(error_code="500", error_message="secret project detail")

    runner.run_live = failing
    with client.websocket_connect(URL) as ws:
        ws.send_json({"type": "text", "text": "hi"})
        message = ws.receive_json()
    assert message["error"] == "live_failed"
    assert "secret" not in json.dumps(message)


def test_go_away_closes_the_session_cleanly(live_client):
    client, runner = live_client

    async def goaway(*, user_id, session_id, live_request_queue, run_config):
        await live_request_queue.get()
        yield Event(go_away=types.LiveServerGoAway())

    runner.run_live = goaway
    tools._sessions.clear()
    with client.websocket_connect(URL) as ws:
        ws.send_json({"type": "text", "text": "hi"})
        with pytest.raises(Exception):
            while True:
                assert ws.receive_json().get("error") is None
    assert tools._sessions == {}


def test_a_draft_that_is_no_longer_current_is_never_shown(live_client):
    client, runner = live_client
    stale = {"draft_id": "old", "status": "complete", "fields": {}, "say": {"hi": "x", "roman": "x", "text": "x", "lang": "hi-IN"},
             "ask": None, "problems": [], "flags": {}, "transcript": ""}

    async def scripted(*, user_id, session_id, live_request_queue, run_config):
        await live_request_queue.get()
        proposal = tools.propose_record("batch 14 oven 2 temperature 180 rejects 3", SimpleNamespace(
            state=(await runner.session_service.get_session(
                app_name=live_agent.APP_NAME, user_id=user_id, session_id=session_id)).state))
        for result in (proposal, {**proposal, "draft_id": "someone-elses"}):
            yield Event(content=types.Content(role="user", parts=[types.Part(
                function_response=types.FunctionResponse(name="propose_record", response=result))]))
        await live_request_queue.get()

    runner.run_live = scripted
    with client.websocket_connect(URL) as ws:
        ws.send_json({"type": "text", "text": "go"})
        seen = [ws.receive_json() for _ in range(3)]
        ws.send_json({"type": "end"})
    assert [m["type"] for m in seen] == ["tool", "draft", "tool"]
    assert seen[1]["draft_id"] == seen[0]["result"]["draft_id"]


def test_flagged_draft_also_sends_a_flag_message():
    result = {"draft_id": "d", "status": "complete", "fields": {"batch_no": 1, "machine": "Oven 2", "temperature_c": 300, "rejects": 1},
              "ask": None, "problems": [], "transcript": "",
              "flags": {"temp_out_of_limit": True, "rejects_over_limit": False},
              "say": {"hi": "ठीक", "roman": "theek", "text": "ठीक", "lang": "hi-IN"}}
    event = Event(content=types.Content(role="user", parts=[types.Part(
        function_response=types.FunctionResponse(name="propose_record", response=result))]))
    kinds = [type(m).__name__ for m in ws_live.event_messages(event)]
    assert kinds == ["Tool", "Draft", "Flag"]


def test_event_error_code_raises_a_fixed_runtime_error():
    with pytest.raises(RuntimeError, match="Live provider returned an error"):
        list(ws_live.event_messages(Event(error_code="x", error_message="leaky detail")))


class Socket:
    def __init__(self):
        self.sent = []

    async def send_json(self, data):
        self.sent.append(data)


def answer(conversation, text):
    socket = Socket()
    return asyncio.run(conversation.answer(socket, text)), socket.sent


@pytest.fixture
def session(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    token = tools.register_session({"station_id": "oven-line", "lang": "hi"})
    yield token
    tools.drop_session(token)


def test_haan_on_a_machine_suggestion_shows_the_new_readback_and_does_not_save(session):
    model = SimpleNamespace(state={"live_session_token": session})
    draft = tools.propose_record("batch 14 oven 5 temperature 180 rejects 3", model)
    assert draft["status"] == "confirm_machine"
    conversation = ws_live.Conversation(session, LiveRequestQueue())
    conversation.visible_id = draft["draft_id"]
    handled, sent = answer(conversation, "haan")
    assert handled
    assert [m["name"] if m["type"] == "tool" else m["type"] for m in sent] == ["confirm", "draft"]
    state = tools.get_session_state(session)
    assert state["draft"]["status"] == "complete" and state["draft"]["fields"]["machine"] == "Oven 2"
    assert state["draft_id"] == conversation.visible_id != draft["draft_id"]
    assert state.get("confirmed_draft_id") is None and not state.get("saved_draft_ids")


@pytest.mark.parametrize("text", ["", "haan batch 15", "kuch aur"])
def test_only_a_pure_answer_can_confirm(session, text):
    model = SimpleNamespace(state={"live_session_token": session})
    draft = tools.propose_record("batch 14 oven 2 temperature 180 rejects 3", model)
    conversation = ws_live.Conversation(session, LiveRequestQueue())
    conversation.visible_id = draft["draft_id"]
    handled, sent = answer(conversation, text)
    assert not handled and sent == []
    assert tools.get_session_state(session).get("confirmed_draft_id") is None


def test_an_answer_for_a_draft_that_is_not_the_visible_one_is_ignored(session):
    model = SimpleNamespace(state={"live_session_token": session})
    tools.propose_record("batch 14 oven 2 temperature 180 rejects 3", model)
    conversation = ws_live.Conversation(session, LiveRequestQueue())
    conversation.visible_id = "stale"
    handled, sent = answer(conversation, "haan")
    assert not handled and sent == []
    assert not tools.get_session_state(session).get("saved_draft_ids")


def test_contradictory_answer_never_saves(session):
    model = SimpleNamespace(state={"live_session_token": session})
    draft = tools.propose_record("batch 14 oven 2 temperature 180 rejects 3", model)
    conversation = ws_live.Conversation(session, LiveRequestQueue())
    conversation.visible_id = draft["draft_id"]
    answer(conversation, "haan nahi")
    state = tools.get_session_state(session)
    assert not state.get("saved_draft_ids") and state.get("confirmed_draft_id") is None
