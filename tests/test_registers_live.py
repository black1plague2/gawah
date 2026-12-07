"""Register-driven Live: the tools validate against the station's register, the model only passes words along.

The "model" here is a script that calls the tools the way Gemini would, with the worker's exact words; nothing
calls Google."""
from types import SimpleNamespace

import pytest
from google.adk.sessions.state import State
from fastapi.testclient import TestClient

from registers_fixtures import MAINTENANCE, PRESSURE, STATION, make_app, setup_factory
from server.agents import live_agent, tools
from server.agents.guards import before_tool_callback
from server.domain.contracts import WitnessResult
from server.registers import store
from server.registers.template import RegisterTemplate
from server.store import db, witness_store


@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    setup_factory(TestClient(make_app()), "acme")
    return tmp_path


def session(register_id="maintenance", factory="acme", worker="w7"):
    station = store.get_station(factory, "line-3")
    template = store.template_for_station(factory, station, register_id)
    token = tools.register_session({
        "station_id": "line-3", "lang": "hi", "factory_id": factory,
        "register_session": {"factory_id": factory, "template": template, "station": station, "worker_id": worker}})
    trusted = tools.trusted_context(token)
    model_ctx = SimpleNamespace(state=State({"station_id": "line-3", "lang": "hi", "live_session_token": token}, {}))
    return tools.get_session_state(token), model_ctx, trusted


def test_the_model_cannot_confirm_or_save_but_the_trusted_path_can(world):
    state, model, trusted = session()
    first = tools.propose_record("machine press 2 repair haan downtime 25 minute", model)
    assert first["status"] == "complete" and first["values"] == {"machine": "Press 2", "repaired": True,
                                                                  "downtime_min": 25}
    assert state["draft_kind"] == "entry"
    assert tools.confirm("haan", model)["error"] == "untrusted_confirmation"
    assert tools.save_record(model)["error"] == "untrusted_save"
    assert before_tool_callback(SimpleNamespace(name="save_record"), {}, model)["error"] == "untrusted_save"
    assert tools.save_record(trusted)["error"] == "unconfirmed_draft"  # no haan yet
    assert tools.confirm("haan", trusted)["answer"] == "yes"
    saved = tools.save_record(trusted)
    assert saved["register_id"] == "maintenance" and saved["register_version"] == 1
    assert saved["values"] == first["values"] and saved["source"] == "voice" and saved["worker_id"] == "w7"
    assert saved["transcript"] == "machine press 2 repair haan downtime 25 minute"
    assert db.query("SELECT COUNT(*) AS n FROM entries")[0]["n"] == 1
    assert tools.save_record(trusted)["error"] in {"already_saved", "incomplete_draft"}  # draft was closed
    assert db.query("SELECT COUNT(*) AS n FROM entries")[0]["n"] == 1


def test_one_question_at_a_time_then_a_read_back_then_haan_saves(world):
    state, model, trusted = session()
    r = tools.propose_record("press 1 repair haan", model)
    assert (r["status"], r["ask"]) == ("need_field", "downtime_min")
    assert tools.save_record(trusted)["error"] == "incomplete_draft"
    assert tools.confirm("haan", trusted)["confirmed_draft_id"] is None  # cannot confirm an incomplete draft
    done = tools.propose_record("45", model)
    assert done["status"] == "complete" and done["values"]["downtime_min"] == 45
    assert done["review"] is False and done["draft_id"] != r["draft_id"]
    tools.confirm("haan", trusted)
    assert tools.save_record(trusted)["values"]["downtime_min"] == 45


def test_a_correction_needs_a_new_read_back_and_a_new_haan(world):
    state, model, trusted = session()
    first = tools.propose_record("press 1 repair haan downtime 20 minute", model)
    tools.confirm("haan", trusted)
    changed = tools.propose_record("downtime 30 minute", model)
    assert changed["values"]["downtime_min"] == 30 and changed["draft_id"] != first["draft_id"]
    assert tools.save_record(trusted)["error"] == "unconfirmed_draft"


def test_nahi_throws_the_draft_away(world):
    state, model, trusted = session()
    tools.propose_record("press 1 repair haan downtime 20 minute", model)
    assert tools.confirm("nahi", trusted)["status"] == "discarded" and state["draft"] is None


def test_values_outside_the_register_are_never_saved(world):
    state, model, trusted = session()
    r = tools.propose_record("press 1 repair haan downtime 5000 minute", model)
    assert r["ask"] == "downtime_min" and r["problems"][0]["reason"] == "impossible"
    assert tools.save_record(trusted)["error"] == "incomplete_draft"


def test_a_review_rule_is_reported_and_the_saved_entry_waits_for_a_supervisor(world):
    state, model, trusted = session()
    r = tools.propose_record("press 1 repair nahi downtime 90 minute", model)
    assert r["review"] is True and r["flags"] == {"long_stop": True, "not_repaired": True}
    tools.confirm("haan", trusted)
    saved = tools.save_record(trusted)
    assert saved["status"] == "needs_review" and saved["flags"] == ["long_stop", "not_repaired"]


def test_typed_words_are_a_typed_entry(world):
    state, model, trusted = session()
    state["input_source"] = "typed"
    tools.propose_record("press 1 repair haan downtime 20 minute", model)
    tools.confirm("haan", trusted)
    assert tools.save_record(trusted)["source"] == "typed"


def test_a_dial_photo_on_any_dial_field_is_checked_and_a_mismatch_holds_the_entry(world):
    state, model, trusted = session("pressure")
    result = WitnessResult(reading=8, unit="bar", legible=True, reason="clear", status="none")
    photo = witness_store.save("line-3", b"img", "jpg", result, factory_id="acme")
    state["witness_id"] = photo["witness_id"]
    tools.propose_record("pressure 11 bar approved yes", model)
    checked = tools.check_dial(model)
    assert checked["result"]["status"] == "mismatch" and checked["result"]["reading"] == 8  # tolerance is 1 bar
    tools.confirm("haan", trusted)
    saved = tools.save_record(trusted)
    assert saved["status"] == "needs_review"
    assert saved["witness"]["pressure"]["status"] == "mismatch" and saved["witness"]["pressure"]["reading"] == 8
    assert saved["witness"]["pressure"]["photo_sha256"]


def test_a_matching_dial_photo_does_not_hold_the_entry(world):
    state, model, trusted = session("pressure")
    result = WitnessResult(reading=8, unit="bar", legible=True, reason="clear", status="none")
    state["witness_id"] = witness_store.save("line-3", b"img", "jpg", result, factory_id="acme")["witness_id"]
    tools.propose_record("pressure 8 bar approved yes", model)
    tools.confirm("haan", trusted)
    saved = tools.save_record(trusted)
    assert saved["status"] == "saved" and saved["witness"]["pressure"]["status"] == "match"


def test_a_photo_in_the_wrong_unit_cannot_be_read_and_holds_the_entry(world):
    state, model, trusted = session("pressure")
    celsius = WitnessResult(reading=8, unit="C", legible=True, reason="clear", status="none")
    state["witness_id"] = witness_store.save("line-3", b"img", "jpg", celsius, factory_id="acme")["witness_id"]
    tools.propose_record("pressure 8 bar approved yes", model)
    tools.confirm("haan", trusted)
    assert tools.save_record(trusted)["witness"]["pressure"]["status"] == "unreadable"


def test_a_vanished_photo_saves_the_entry_without_a_witness(world):
    state, model, trusted = session("pressure")
    state["witness_id"] = "f" * 32
    tools.propose_record("pressure 8 bar approved yes", model)
    tools.confirm("haan", trusted)
    saved = tools.save_record(trusted)
    assert saved["witness"] == {} and saved["status"] == "saved"


def test_the_downtime_and_shift_tools_answer_for_registers(world):
    state, model, trusted = session()
    assert tools.log_downtime("oven 1 20 minute power cut", model)["error"] == "not_available"
    assert tools.shift_status(model) == {"entries_today": 0, "needs_review": 0}
    tools.propose_record("press 1 repair haan downtime 20 minute", model)
    tools.confirm("haan", trusted)
    tools.save_record(trusted)
    assert tools.shift_status(model) == {"entries_today": 1, "needs_review": 0}


def test_the_agent_is_built_from_the_register(world):
    station = store.get_station("acme", "line-3")
    template = store.template_for_station("acme", station, "maintenance")
    runner = live_agent.build_runner(model="gemini-test-model", template=template, station=station)
    names = {t.name for t in runner.agent.tools}
    assert names == {"propose_record", "confirm", "save_record", "log_downtime", "check_dial", "shift_status"}
    propose = next(t for t in runner.agent.tools if t.name == "propose_record")
    assert "downtime_min" in propose.description and "one of Press 1, Press 2" in propose.description
    assert "Maintenance" in runner.agent.instruction and "downtime_min" in runner.agent.instruction
    assert "batch" not in runner.agent.instruction.lower().replace("batch_no", "")
    schema = propose._get_declaration()
    assert list(schema.parameters_json_schema["properties"]) == ["utterance"]  # the model passes only the words
    plain = live_agent.build_runner(model="gemini-test-model")
    assert "production details" in plain.agent.instruction  # the original production prompt is unchanged


def test_run_config_hints_come_from_the_register(world):
    station = store.get_station("acme", "line-3")
    template = store.template_for_station("acme", station, "maintenance")
    run = live_agent.build_run_config(station, "hi", template)
    vocabulary = run.input_audio_transcription.custom_vocabulary
    assert "Press 1" in vocabulary and "downtime" in vocabulary and len(vocabulary) <= 100


# ---- through the WebSocket and the dial-photo route ----

def _register_station_in_default_factory():
    from server.registers.template import RegisterTemplate
    store.save_register("default", RegisterTemplate.model_validate(MAINTENANCE))
    store.create_station("default", {**STATION, "register_ids": ["maintenance"]})


def test_a_register_station_works_end_to_end_over_the_websocket(monkeypatch, world):
    from google.adk.events import Event
    from google.adk.sessions import InMemorySessionService
    from google.genai import types
    from server.main import app
    from test_live_ws import EchoRunner

    _register_station_in_default_factory()
    runner = EchoRunner()
    built = {}
    monkeypatch.setattr(live_agent, "vertex_ready", lambda: True)
    monkeypatch.setattr(live_agent, "build_runner", lambda **kwargs: built.update(kwargs) or runner)

    async def scripted(*, user_id, session_id, live_request_queue, run_config):
        session = await runner.session_service.get_session(app_name=live_agent.APP_NAME, user_id=user_id, session_id=session_id)
        context = SimpleNamespace(state=session.state)
        assert "downtime" in run_config.input_audio_transcription.custom_vocabulary  # hints from the register
        while True:
            request = await live_request_queue.get()
            if request.activity_end is not None:
                result = tools.propose_record("press 1 repair haan downtime 20 minute", context)
                assert tools.save_record(context)["error"] == "untrusted_save"
                yield Event(content=types.Content(role="user", parts=[types.Part(
                    function_response=types.FunctionResponse(name="propose_record", response=result))]))
            if request.close:
                return

    runner.run_live = scripted
    with TestClient(app) as client, client.websocket_connect("/ws/live?station=line-3&lang=hi") as ws:
        assert built["template"].id == "maintenance" and built["station"]["id"] == "line-3"
        ws.send_json({"type": "activity_start"})
        ws.send_bytes(bytes(640))
        ws.send_json({"type": "activity_end"})
        proposed = ws.receive_json()
        assert proposed["name"] == "propose_record" and proposed["result"]["values"]["downtime_min"] == 20
        ws.send_json({"type": "text", "text": "haan"})
        assert ws.receive_json()["name"] == "confirm"
        saved = ws.receive_json()
        assert saved["name"] == "save_record" and saved["result"]["register_id"] == "maintenance"
        assert saved["result"]["status"] == "saved"
        ws.send_json({"type": "end"})
    assert [e["values"]["downtime_min"] for e in store.list_entries("default")] == [20]


def test_an_unknown_station_or_register_is_refused(monkeypatch, world):
    from starlette.websockets import WebSocketDisconnect
    from server.main import app

    _register_station_in_default_factory()
    monkeypatch.setattr(live_agent, "vertex_ready", lambda: True)
    for query in ("station=nowhere&lang=hi", "station=line-3&lang=hi&register=pressure", "station=line-3&lang=xx"):
        with TestClient(app) as client, client.websocket_connect(f"/ws/live?{query}") as ws:
            assert ws.receive_json()["error"] == "invalid_message"
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()


def test_the_dial_photo_route_reads_any_dial_field(monkeypatch, world):
    from unittest.mock import MagicMock
    from server.agents import witness
    from server.main import app

    _register_station_in_default_factory()
    from server.registers.template import RegisterTemplate
    store.save_register("default", RegisterTemplate.model_validate(PRESSURE))
    db.query("DELETE FROM stations")
    store.create_station("default", {**STATION, "register_ids": ["maintenance", "pressure"]})
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))
    reader = MagicMock(return_value=WitnessResult(reading=8, unit="bar", legible=True, reason="ok", status="none"))
    monkeypatch.setattr(witness, "read_dial", reader)
    png = b"\x89PNG\r\n\x1a\n" + b"synthetic"
    client = TestClient(app)
    up = client.post("/api/witness", data={"station_id": "line-3", "spoken_c": "8", "field": "pressure"},
                     files={"file": ("d.png", png, "image/png")})
    assert up.status_code == 200 and up.json()["status"] == "match"  # 8 bar spoken, 8 bar read
    assert reader.call_args.kwargs["field"].key == "pressure"
    no_field = client.post("/api/witness", data={"station_id": "line-3", "spoken_c": "8", "field": "downtime_min"},
                           files={"file": ("d.png", png, "image/png")})
    assert no_field.status_code == 422
    saved = client.post("/api/entries", json={
        "register_id": "pressure", "station_id": "line-3", "values": {"pressure": 8, "approved": True},
        "witnesses": {"pressure": up.json()["witness_id"]}})
    assert saved.status_code == 201 and saved.json()["witness"]["pressure"]["status"] == "match"
    again = client.post("/api/entries", json={
        "register_id": "pressure", "station_id": "line-3", "values": {"pressure": 8, "approved": True},
        "witnesses": {"pressure": up.json()["witness_id"]}})
    assert again.status_code == 422  # one photo, one entry
