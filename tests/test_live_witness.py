"""Live voice mode attaches the HTTP-uploaded dial photo to the saved record."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.adk.events import Event
from google.adk.sessions.state import State
from google.genai import types

from server.agents import live_agent, tools
from server.domain.contracts import WitnessResult
from server.main import app
from server.store import db, witness_store
from tests.test_live_ws import EchoRunner

WORDS = "batch 14 oven 2 temperature 180 rejects 3"


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)


def photo(station="oven-line", reading=150):
    result = WitnessResult(reading=reading, unit="C", legible=True, reason="ok", status="none")
    return witness_store.save(station, b"\x89PNG\r\n\x1a\nimg" + bytes([reading % 256]), "png", result)


def live_ws(monkeypatch, script=None):
    runner = EchoRunner()
    monkeypatch.setattr(live_agent, "vertex_ready", lambda: True)
    monkeypatch.setattr(live_agent, "build_runner", lambda: runner)
    if script:
        runner.run_live = script(runner)
    return TestClient(app)


def propose_script(runner):
    async def scripted(*, user_id, session_id, live_request_queue, run_config):
        session = await runner.session_service.get_session(
            app_name=live_agent.APP_NAME, user_id=user_id, session_id=session_id)
        context = SimpleNamespace(state=session.state)
        while True:
            request = await live_request_queue.get()
            if request.activity_end is not None:
                result = tools.propose_record(WORDS, context)
                yield Event(content=types.Content(role="user", parts=[types.Part(
                    function_response=types.FunctionResponse(name="propose_record", response=result))]))
            if request.close:
                return
    return scripted


def speak_draft(ws):
    ws.send_json({"type": "activity_start"})
    ws.send_bytes(bytes(640))
    ws.send_json({"type": "activity_end"})
    assert ws.receive_json()["name"] == "propose_record"
    assert ws.receive_json()["type"] == "draft"


@pytest.fixture(autouse=True)
def no_leftover_sessions():
    """A busy machine can finish an earlier test's socket cleanup late; start from no sessions."""
    tools._sessions.clear()
    yield


def only_session():
    (state,) = tools._sessions.values()
    return state


def test_witness_message_stores_a_valid_id_in_session_state(monkeypatch):
    stored = photo()
    with live_ws(monkeypatch) as client, client.websocket_connect("/ws/live?station=oven-line&lang=hi") as ws:
        ws.send_json({"type": "witness", "witness_id": stored["witness_id"]})
        ws.send_json({"type": "text", "text": "haan"})
        assert ws.receive_json()["type"] == "transcript_in"
        assert only_session()["witness_id"] == stored["witness_id"]


@pytest.mark.parametrize("kind", ["unknown", "other_station", "used"])
def test_bad_witness_id_gets_error_and_is_not_stored(monkeypatch, kind):
    stored = photo(station="packing-line" if kind == "other_station" else "oven-line")
    wid = {"unknown": "a" * 32}.get(kind, stored["witness_id"])
    if kind == "used":
        witness_store.consume(wid)
    with live_ws(monkeypatch) as client, client.websocket_connect("/ws/live?station=oven-line&lang=hi") as ws:
        ws.send_json({"type": "witness", "witness_id": wid})
        assert ws.receive_json()["type"] == "error"
        assert not only_session().get("witness_id")


def test_malformed_witness_id_is_a_protocol_error(monkeypatch):
    with live_ws(monkeypatch) as client, client.websocket_connect("/ws/live?station=oven-line&lang=hi") as ws:
        ws.send_json({"type": "witness", "witness_id": "../x"})
        assert ws.receive_json()["error"] == "invalid_message"


def test_live_haan_save_attaches_mismatch_witness_and_clears_it(monkeypatch):
    stored = photo(reading=150)  # spoken 180 vs dial 150
    with live_ws(monkeypatch, propose_script) as client, \
            client.websocket_connect("/ws/live?station=oven-line&lang=hi") as ws:
        ws.send_json({"type": "witness", "witness_id": stored["witness_id"]})
        speak_draft(ws)
        ws.send_json({"type": "text", "text": "haan"})
        assert ws.receive_json()["name"] == "confirm"
        assert ws.receive_json()["name"] == "save_record"
        row = ws.receive_json()["row"]
        assert row["needs_review"] is True and row["witness_status"] == "mismatch"
        assert row["photo_sha256"] == stored["photo_sha256"]
        assert not only_session().get("witness_id")
        with pytest.raises(ValueError):  # single use
            witness_store.consume(stored["witness_id"])
            witness_store.resolve(stored["witness_id"], "oven-line", 180)


def test_second_record_does_not_inherit_the_witness(monkeypatch):
    stored = photo(reading=150)
    with live_ws(monkeypatch, propose_script) as client, \
            client.websocket_connect("/ws/live?station=oven-line&lang=hi") as ws:
        ws.send_json({"type": "witness", "witness_id": stored["witness_id"]})
        speak_draft(ws)
        ws.send_json({"type": "text", "text": "haan"})
        for _ in range(3):
            ws.receive_json()
        speak_draft(ws)
        ws.send_json({"type": "text", "text": "haan"})
        assert ws.receive_json()["name"] == "confirm"
        assert ws.receive_json()["name"] == "save_record"
        row = ws.receive_json()["row"]
        assert row["photo_sha256"] is None and row["witness_status"] == "none"


def test_discarding_a_draft_clears_the_witness():
    stored = photo()
    context = SimpleNamespace(state=State({"station_id": "oven-line", "lang": "hi",
                                           "witness_id": stored["witness_id"]}, {}))
    tools.propose_record(WORDS, context)
    tools.confirm("nahi", context)
    assert not context.state.get("witness_id")


def test_failed_insert_releases_the_marker(monkeypatch):
    stored = photo()
    context = SimpleNamespace(state=State({"station_id": "oven-line", "lang": "hi"}, {}))
    tools.propose_record(WORDS, context)
    context.state["witness_id"] = stored["witness_id"]
    tools.confirm("haan", context)
    monkeypatch.setattr(db, "add_row", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk")))
    with pytest.raises(RuntimeError):
        tools.save_record(context)
    witness_store.resolve(stored["witness_id"], "oven-line", 180)  # still usable
    assert context.state["witness_id"] == stored["witness_id"]


# ---- A photo whose upload began before a save/discard must not attach afterwards ----

def attach_after_close(monkeypatch, received_offset, closing):
    """Close a record (save or discard), then attach a photo received offset seconds from the close.
    Returns the stored photo and the session's attached witness ID after both attaches."""
    with live_ws(monkeypatch, propose_script) as client, \
            client.websocket_connect("/ws/live?station=oven-line&lang=hi") as ws:
        speak_draft(ws)
        ws.send_json({"type": "text", "text": closing})
        for _ in range(3 if closing == "haan" else 1):  # confirm, save_record, saved | confirm
            ws.receive_json()
        closed = only_session()["last_closed_at"]
        result = WitnessResult(reading=150, unit="C", legible=True, reason="ok", status="none")
        stored = witness_store.save("oven-line", b"\x89PNG\r\n\x1a\nimg", "png", result,
                                    received_at=closed + received_offset)
        ws.send_json({"type": "witness", "witness_id": stored["witness_id"]})
        ws.send_json({"type": "witness", "witness_id": "a" * 32})  # unknown: its error orders the check
        ws.receive_json()  # one error: the stale photo's (if rejected) or the unknown ID's
        return stored, only_session().get("witness_id")


@pytest.mark.parametrize("closing", ["haan", "nahi"])
def test_witness_received_before_a_close_is_rejected(monkeypatch, closing):
    _, attached = attach_after_close(monkeypatch, -5.0, closing)
    assert not attached


@pytest.mark.parametrize("closing", ["haan", "nahi"])
def test_witness_received_after_a_close_attaches(monkeypatch, closing):
    stored, attached = attach_after_close(monkeypatch, 5.0, closing)
    assert attached == stored["witness_id"]


def test_saving_clears_the_witness_and_stamps_the_close():
    stored = photo()
    context = SimpleNamespace(state=State({"station_id": "oven-line", "lang": "hi",
                                           "witness_id": stored["witness_id"]}, {}))
    tools.propose_record(WORDS, context)
    tools.confirm("haan", context)
    tools.save_record(context)
    assert not context.state.get("witness_id") and context.state["last_closed_at"] > 0
