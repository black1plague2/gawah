"""The frozen WebSocket protocol exercised with an offline ADK runner seam."""
import asyncio

import pytest
from fastapi.testclient import TestClient
from google.adk.events import Event
from google.adk.sessions import InMemorySessionService
from google.genai import types
from starlette.websockets import WebSocketDisconnect

from server import config
from server.agents import live_agent, tools
from server.main import app
from server.domain import parser


class EchoRunner:
    def __init__(self):
        self.session_service = InMemorySessionService()
        self.requests = []
        self.stopped = False

    async def run_live(self, *, user_id, session_id, live_request_queue, run_config):
        try:
            while True:
                request = await live_request_queue.get()
                self.requests.append(request)
                if request.close:
                    return
                if request.content:
                    yield Event(input_transcription=types.Transcription(
                        text=request.content.parts[0].text, finished=True))
                if request.activity_end is not None:
                    yield Event(output_transcription=types.Transcription(text="Theek hai", finished=True))
                    yield Event(content=types.Content(role="model", parts=[
                        types.Part(inline_data=types.Blob(data=b"\x01\x00" * 480, mime_type="audio/pcm;rate=24000"))]))
                    yield Event(interrupted=True)
        finally:
            self.stopped = True


@pytest.fixture
def live_client(monkeypatch):
    runner = EchoRunner()
    monkeypatch.setattr(live_agent, "vertex_ready", lambda: True)
    monkeypatch.setattr(live_agent, "build_runner", lambda: runner)
    with TestClient(app) as client:
        yield client, runner


def test_audio_text_and_manual_activity_cross_the_proxy(live_client):
    client, runner = live_client
    with client.websocket_connect(f"/ws/live?station={config.STATION['id']}&lang=hi") as ws:
        ws.send_json({"type": "activity_start"})
        ws.send_bytes(b"\x00\x00" * 320)
        ws.send_json({"type": "activity_end"})
        assert ws.receive_json() == {"type": "transcript_out", "text": "Theek hai", "finished": True}
        assert ws.receive_bytes() == b"\x01\x00" * 480
        assert ws.receive_json() == {"type": "interrupted"}
        ws.send_json({"type": "text", "text": "haan"})
        assert ws.receive_json() == {"type": "transcript_in", "text": "haan", "finished": True}
        ws.send_json({"type": "end"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    assert runner.requests[0].activity_start is not None
    assert runner.requests[1].blob.mime_type == "audio/pcm;rate=16000"
    assert runner.requests[2].activity_end is not None
    assert runner.stopped


def test_proposal_yields_exact_visible_readback_and_queues_spoken_request(live_client):
    client, runner = live_client
    proposal = parser.parse("batch 14 oven 2 temperature 180 rejects 3", config.STATION)
    proposal["draft_id"] = "draft-id"

    async def scripted(*, user_id, session_id, live_request_queue, run_config):
        request = await live_request_queue.get()
        assert request.content.parts[0].text == "start"
        session = await runner.session_service.get_session(app_name=live_agent.APP_NAME, user_id=user_id, session_id=session_id)
        state = tools.get_session_state(session.state["live_session_token"])
        state.update(draft=proposal, draft_id=proposal["draft_id"])
        tool_response = types.Content(role="user", parts=[types.Part(
            function_response=types.FunctionResponse(name="propose_record", response=proposal))])
        yield Event(content=tool_response)
        # ADK enqueues the tool result when its generator resumes after yielding.
        live_request_queue.send_content(tool_response)
        assert (await live_request_queue.get()).content.parts[0].function_response is not None
        request = await live_request_queue.get()
        runner.requests.append(request)
        yield Event(output_transcription=types.Transcription(text="requested", finished=True))
        await live_request_queue.get()

    runner.run_live = scripted
    with client.websocket_connect(f"/ws/live?station={config.STATION['id']}&lang=hi") as ws:
        ws.send_json({"type": "text", "text": "start"})
        assert ws.receive_json()["type"] == "tool"
        draft = ws.receive_json()
        assert draft["type"] == "draft"
        assert draft["say"] == proposal["say"]
        assert ws.receive_json()["text"] == "requested"
        assert proposal["say"]["text"] in runner.requests[-1].content.parts[0].text
        ws.send_json({"type": "end"})


@pytest.mark.parametrize("answer,saved", [("haan", True), ("nahi", False)])
def test_server_verifies_worker_answer_and_saves_only_haan(monkeypatch, tmp_path, answer, saved):
    from types import SimpleNamespace
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    runner = EchoRunner()
    monkeypatch.setattr(live_agent, "vertex_ready", lambda: True)
    monkeypatch.setattr(live_agent, "build_runner", lambda: runner)

    async def scripted(*, user_id, session_id, live_request_queue, run_config):
        session = await runner.session_service.get_session(app_name=live_agent.APP_NAME, user_id=user_id, session_id=session_id)
        context = SimpleNamespace(state=session.state)
        while True:
            request = await live_request_queue.get()
            if request.activity_end is not None:
                result = tools.propose_record("batch 14 oven 2 temperature 180 rejects 3", context)
                assert tools.save_record(context)["error"] == "untrusted_save"
                yield Event(content=types.Content(role="user", parts=[types.Part(
                    function_response=types.FunctionResponse(name="propose_record", response=result))]))
            if request.close:
                return

    runner.run_live = scripted
    with TestClient(app) as client, client.websocket_connect("/ws/live?station=oven-line&lang=hi") as ws:
        before = len(client.get("/api/rows").json()["rows"])
        ws.send_json({"type": "activity_start"})
        ws.send_bytes(bytes(640))
        ws.send_json({"type": "activity_end"})
        assert ws.receive_json()["name"] == "propose_record"
        assert ws.receive_json()["type"] == "draft"
        ws.send_json({"type": "text", "text": answer})
        assert ws.receive_json()["name"] == "confirm"
        if saved:
            assert ws.receive_json()["name"] == "save_record"
            assert ws.receive_json()["row"]["batch_no"] == 14
        assert len(client.get("/api/rows").json()["rows"]) == before + int(saved)
        ws.send_json({"type": "end"})


def test_spoken_haan_confirms_only_a_current_visible_draft(monkeypatch, tmp_path):
    from types import SimpleNamespace
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    runner = EchoRunner()
    monkeypatch.setattr(live_agent, "vertex_ready", lambda: True)
    monkeypatch.setattr(live_agent, "build_runner", lambda: runner)

    async def scripted(*, user_id, session_id, live_request_queue, run_config):
        session = await runner.session_service.get_session(app_name=live_agent.APP_NAME, user_id=user_id, session_id=session_id)
        context = SimpleNamespace(state=session.state)
        turns = 0
        while True:
            request = await live_request_queue.get()
            if request.activity_end is not None:
                turns += 1
                if turns == 1:
                    result = tools.propose_record("batch 14 oven 2 temperature 180 rejects 3", context)
                    yield Event(content=types.Content(role="user", parts=[types.Part(
                        function_response=types.FunctionResponse(name="propose_record", response=result))]))
                else:
                    yield Event(input_transcription=types.Transcription(text="haan", finished=True))
            if request.close:
                return

    runner.run_live = scripted
    with TestClient(app) as client, client.websocket_connect("/ws/live?station=oven-line&lang=hi") as ws:
        for turn in range(2):
            ws.send_json({"type": "activity_start"})
            ws.send_bytes(bytes(640))
            ws.send_json({"type": "activity_end"})
            if turn == 0:
                assert ws.receive_json()["name"] == "propose_record"
                assert ws.receive_json()["type"] == "draft"
        assert ws.receive_json()["name"] == "confirm"
        assert ws.receive_json()["name"] == "save_record"
        assert ws.receive_json()["type"] == "saved"
        assert ws.receive_json()["type"] == "transcript_in"
        assert client.get("/api/rows").json()["rows"][0]["source"] == "live"
        ws.send_json({"type": "end"})


@pytest.mark.parametrize("lang", list(config.LANGS))
def test_tap_labels_are_recognized_for_all_languages(lang):
    pack = parser.PACKS[lang]
    for label, expected in (("yes", "yes"), ("no", "no")):
        text = config.LANGS[lang]["labels"][label]
        assert parser.confirm(text, lang) == expected
        assert set(parser.tokenize(text)) <= pack.yes | pack.no | parser.TAG_NA


def test_live_sessions_are_capped_and_the_slot_is_freed_on_close(live_client, monkeypatch):
    from server.api import ws_live
    client, _ = live_client
    monkeypatch.setattr(ws_live, "MAX_SESSIONS", 1)
    url = f"/ws/live?station={config.STATION['id']}&lang=hi"
    with client.websocket_connect(url):
        with client.websocket_connect(url) as second:
            assert second.receive_json()["error"] == "busy"
            with pytest.raises(WebSocketDisconnect) as closed:
                second.receive_json()
            assert closed.value.code == 1013
    with client.websocket_connect(url) as again:
        again.send_json({"type": "text", "text": "haan"})
        assert again.receive_json()["type"] == "transcript_in"
    assert ws_live._active == 0


def test_cross_site_origin_is_refused_before_a_session_opens(live_client):
    client, runner = live_client
    url = f"/ws/live?station={config.STATION['id']}&lang=hi"
    with pytest.raises(WebSocketDisconnect) as refused:
        with client.websocket_connect(url, headers={"origin": "https://evil.example"}):
            pass
    assert refused.value.code == 1008
    assert runner.requests == [] and not runner.stopped


def test_same_origin_and_missing_origin_are_allowed(live_client):
    client, _ = live_client
    url = f"/ws/live?station={config.STATION['id']}&lang=hi"
    for headers in ({}, {"origin": "http://testserver"}):
        with client.websocket_connect(url, headers=headers) as ws:
            ws.send_json({"type": "text", "text": "haan"})
            assert ws.receive_json()["type"] == "transcript_in"
