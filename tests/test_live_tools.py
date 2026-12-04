"""Public Live tools use the parser and existing record storage, offline."""
from types import SimpleNamespace

import pytest
from google.adk.sessions.state import State

from server import config
from server.agents import tools
from server.domain import parser
from server.store import db, events

WORDS = "Batch chaudah, oven do, ek sau assi degree, teen reject"


@pytest.fixture
def context(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return SimpleNamespace(state=State({"station_id": "oven-line", "lang": "hi"}, {}))


def test_proposal_returns_parser_readback_and_tracks_draft(context):
    result = tools.propose_record(WORDS, context)
    expected = parser.parse(WORDS, config.STATION)
    assert {key: result[key] for key in expected} == expected
    assert result["fields"] == {"batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3}
    assert result["draft_id"] == context.state["draft_id"]
    assert context.state["draft"] == result
    assert context.state["confirmed_draft_id"] is None


def test_haan_confirms_current_draft_and_correction_requires_another_haan(context):
    first = tools.propose_record(WORDS, context)
    assert tools.confirm("haan", context)["answer"] == "yes"
    assert context.state["confirmed_draft_id"] == first["draft_id"]
    changed = tools.propose_record("temperature 185", context)
    assert changed["fields"]["temperature_c"] == 185
    assert changed["draft_id"] != first["draft_id"]
    assert context.state["confirmed_draft_id"] is None


@pytest.mark.parametrize("answer, expected", [("nahi", "no"), ("pata nahi", "unclear")])
def test_nonaffirmative_answer_revokes_confirmation(context, answer, expected):
    tools.propose_record(WORDS, context)
    tools.confirm("haan", context)
    assert tools.confirm(answer, context)["answer"] == expected
    assert context.state["confirmed_draft_id"] is None
    assert bool(context.state["draft"]) is (expected == "unclear")


def test_missing_value_uses_expect_and_cannot_be_confirmed(context):
    first = tools.propose_record("batch 14 oven 2 temperature 180", context)
    assert first["ask"] == "rejects"
    tools.confirm("haan", context)
    assert context.state["confirmed_draft_id"] is None
    complete = tools.propose_record("3", context)
    assert complete["status"] == "complete"
    assert complete["fields"]["rejects"] == 3


def test_machine_suggestion_haan_produces_readback_but_requires_separate_confirmation(context):
    proposal = tools.propose_record("batch 14 open 2 temperature 180 rejects 3", context)
    assert proposal["status"] == "confirm_machine"
    accepted = tools.confirm("haan", context)
    assert accepted["fields"]["machine"] == "Oven 2"
    assert accepted["status"] == "complete"
    assert context.state["confirmed_draft_id"] is None
    assert accepted["draft_id"] != proposal["draft_id"]
    tools.confirm("haan", context)
    assert context.state["confirmed_draft_id"] == accepted["draft_id"]


def test_confirmed_record_is_saved_once_and_next_draft_starts_empty(context):
    tools.propose_record(WORDS, context)
    tools.confirm("haan", context)
    saved = tools.save_record(context)
    assert saved["batch_no"] == 14
    assert saved["source"] == "live"
    assert saved["transcript"] == WORDS
    assert db.list_rows(0, 200)[0] == saved
    assert context.state["draft"] is None
    assert context.state["confirmed_draft_id"] is None
    assert "error" in tools.save_record(context)
    assert len(db.list_rows(0, 200)) == 6
    fresh = tools.propose_record("batch 15", context)
    assert fresh["fields"] == {"batch_no": 15, "machine": None, "temperature_c": None, "rejects": None}


@pytest.mark.parametrize("answer", [None, "nahi", "pata nahi"])
def test_direct_save_cannot_bypass_guard(context, answer):
    tools.propose_record(WORDS, context)
    if answer:
        tools.confirm(answer, context)
    assert "error" in tools.save_record(context)
    assert len(db.list_rows(0, 200)) == 5


def test_store_failure_keeps_draft_available_for_retry(context, monkeypatch):
    tools.propose_record(WORDS, context)
    tools.confirm("haan", context)
    actual = db.add_row
    def failed(*args, **kwargs):
        raise OSError("storage unavailable")
    monkeypatch.setattr(db, "add_row", failed)
    with pytest.raises(OSError):
        tools.save_record(context)
    assert context.state["draft"]["status"] == "complete"
    monkeypatch.setattr(db, "add_row", actual)
    assert tools.save_record(context)["batch_no"] == 14


def test_optional_tools_report_stub_status_and_existing_shift_summary(context):
    assert tools.log_downtime("oven 2 band 25 minute", context) == {"status": "not_available"}
    assert tools.shift_status(context) == events.stats("oven-line", events.today())["shift"]


def test_registered_session_accepts_only_trusted_confirmation(context):
    token = tools.register_session({"station_id": "oven-line", "lang": "hi"})
    model = SimpleNamespace(state={"live_session_token": token})
    trusted = tools.trusted_context(token)
    try:
        proposal = tools.propose_record(WORDS, model)
        assert tools.confirm("haan", model)["error"] == "untrusted_confirmation"
        assert tools.save_record(model)["error"] == "untrusted_save"
        assert tools.get_session_state(token).get("confirmed_draft_id") is None
        assert tools.confirm("haan", trusted)["confirmed_draft_id"] == proposal["draft_id"]
        assert tools.save_record(model)["error"] == "untrusted_save"
        assert tools.save_record(trusted)["batch_no"] == 14
        assert len(db.list_rows(0, 200)) == 6
    finally:
        tools.drop_session(token)
    with pytest.raises(KeyError):
        tools.get_session_state(token)


def test_check_dial_uses_witness_store_with_server_owned_draft(context, monkeypatch):
    from server.domain.contracts import WitnessResult
    from server.store import witness_store
    calls = []
    def resolve(witness_id, station_id, spoken_c):
        calls.append((witness_id, station_id, spoken_c))
        return {"witness": WitnessResult(reading=180, legible=True, reason="ok", status="match"),
                "photo_url": "/photos/x.jpg", "photo_sha256": "0" * 64}
    monkeypatch.setattr(witness_store, "resolve", resolve)
    assert tools.check_dial(context) == {"status": "not_available"}
    tools.propose_record(WORDS, context)
    context.state["witness_id"] = "a" * 32
    result = tools.check_dial(context)
    assert calls == [("a" * 32, "oven-line", 180)]
    assert result["result"]["status"] == "match" and result["photo_url"] == "/photos/x.jpg"


def test_check_dial_reports_unusable_photo_without_leaking(context, monkeypatch):
    from server.store import witness_store
    monkeypatch.setattr(witness_store, "resolve", lambda *a: (_ for _ in ()).throw(ValueError("secret path")))
    context.state["witness_id"] = "a" * 32
    assert tools.check_dial(context) == {"status": "not_available"}
