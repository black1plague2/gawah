"""Save authorization at the ADK before-tool seam."""
from types import SimpleNamespace

import pytest

from server.agents.guards import before_tool_callback
from server.agents import tools


def complete_state():
    return {"draft_id": "current", "confirmed_draft_id": "current", "saved_draft_ids": [],
            "draft": {"status": "complete", "draft_id": "current", "problems": [],
                      "fields": {"batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 0}}}


def call(name, state):
    return before_tool_callback(SimpleNamespace(name=name), {}, SimpleNamespace(state=state))


@pytest.mark.parametrize("name", ["propose_record", "confirm", "log_downtime", "check_dial", "shift_status"])
def test_known_nonsaving_tools_are_allowed_without_a_draft(name):
    assert call(name, {}) is None


def test_unknown_tool_is_refused():
    assert call("delete_records", {})["error"] == "unknown_tool"


@pytest.mark.parametrize("change", [
    {"draft": None}, {"draft_id": None},
    {"draft": {"status": "need_field", "fields": {}}},
    {"draft": {"status": "complete", "fields": {"batch_no": 14}}},
    {"draft": {"status": "complete", "fields": {"batch_no": 14, "machine": "Oven 2", "temperature_c": None, "rejects": 0}}},
])
def test_save_refuses_missing_or_incomplete_draft(change):
    assert call("save_record", {**complete_state(), **change})["error"] == "incomplete_draft"


def test_save_refuses_unresolved_parser_problems():
    state = complete_state()
    state["draft"]["problems"] = [{"field": "machine", "reason": "unknown_machine", "value": "Oven 8"}]
    assert call("save_record", state)["error"] == "incomplete_draft"


@pytest.mark.parametrize("confirmation", [None, "old"])
def test_save_refuses_absent_or_stale_haan(confirmation):
    state = {**complete_state(), "confirmed_draft_id": confirmation}
    assert call("save_record", state)["error"] == "unconfirmed_draft"


def test_save_refuses_repeated_draft_even_if_confirmation_is_present():
    state = {**complete_state(), "saved_draft_ids": ["current"]}
    assert call("save_record", state)["error"] == "already_saved"


def test_save_refuses_draft_with_mismatched_identity():
    state = complete_state()
    state["draft"]["draft_id"] = "older"
    assert call("save_record", state)["error"] == "incomplete_draft"


def test_save_accepts_complete_current_confirmed_draft_with_zero_rejects():
    assert call("save_record", complete_state()) is None


@pytest.mark.parametrize("name", ["confirm", "save_record"])
def test_registered_sessions_refuse_model_confirmation_and_save(name):
    token = tools.register_session(complete_state())
    try:
        assert call(name, {"live_session_token": token})["error"] == "untrusted_" + ("confirmation" if name == "confirm" else "save")
    finally:
        tools.drop_session(token)
