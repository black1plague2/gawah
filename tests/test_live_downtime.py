"""Live downtime: the model proposes, only a trusted yes answer saves."""
import asyncio
from types import SimpleNamespace

import pytest
from google.adk.live.live_request_queue import LiveRequestQueue

from server.agents import guards, tools
from server.api.ws_live import Conversation
from server.store import db

WORDS = "oven 2 band tha bees minute bijli gayi"


class Socket:
    def __init__(self):
        self.sent = []

    async def send_json(self, data):
        self.sent.append(data)


@pytest.fixture
def session(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    token = tools.register_session({"station_id": "oven-line", "lang": "hi"})
    yield token
    tools.drop_session(token)


def propose(token, text=WORDS):
    model = SimpleNamespace(state={"live_session_token": token})
    result = tools.log_downtime(text, model)
    conversation = Conversation(token, LiveRequestQueue())
    conversation.visible_id = result["draft_id"]
    return model, result, conversation


def rows():
    return db.query("SELECT * FROM downtime")


def answer(conversation, text):
    socket = Socket()
    handled = asyncio.run(conversation.answer(socket, text))
    return handled, socket.sent


def test_proposal_is_a_server_owned_draft_with_readback(session):
    _, result, _ = propose(session)
    assert result["status"] == "complete"
    assert result["fields"] == {"machine": "Oven 2", "minutes": 20, "reason_code": "power_cut"}
    assert "20" in result["say"]["roman"] and result["say"]["text"]
    state = tools.get_session_state(session)
    assert (state["draft_kind"], state["draft_id"]) == ("downtime", result["draft_id"])
    assert rows() == []


def test_haan_saves_sealed_downtime(session):
    _, result, conversation = propose(session)
    handled, sent = answer(conversation, "haan")
    assert handled
    [saved] = rows()
    assert (saved["machine"], saved["minutes"], saved["reason_code"], saved["source"]) == ("Oven 2", 20, "power_cut", "live")
    assert saved["seal_hash"] and saved["transcript"] == WORDS
    assert sent[-1]["name"] == "save_record" and sent[-1]["result"]["id"] == saved["id"]
    state = tools.get_session_state(session)
    assert state["draft"] is None and result["draft_id"] in state["saved_draft_ids"]


def test_nahi_discards_without_saving(session):
    _, _, conversation = propose(session)
    answer(conversation, "nahi")
    assert rows() == []
    assert tools.get_session_state(session)["draft"] is None


def test_model_cannot_confirm_or_save(session):
    model, result, _ = propose(session)
    assert tools.confirm("haan", model)["error"] == "untrusted_confirmation"
    assert tools.save_record(model)["error"] == "untrusted_save"
    tool = SimpleNamespace(name="save_record")
    assert guards.before_tool_callback(tool, {}, model)["error"] == "untrusted_save"
    assert rows() == []


def test_save_needs_confirmation_even_for_trusted_caller(session):
    _, _, _ = propose(session)
    assert tools.save_record(tools.trusted_context(session))["error"] == "unconfirmed_draft"
    assert rows() == []


def test_correction_containing_haan_does_not_save(session):
    _, _, conversation = propose(session)
    handled, _ = answer(conversation, "haan par tees minute tha")
    assert not handled and rows() == []


def test_incomplete_draft_cannot_be_saved_and_follow_up_completes_it(session):
    model, first, conversation = propose(session, "oven 1 breakdown")
    assert first["status"] == "need_field" and first["ask"] == "minutes"
    assert answer(conversation, "haan")[0] is False
    second = tools.log_downtime("bees minute", model)
    assert second["status"] == "complete" and second["fields"]["minutes"] == 20
    assert rows() == []


def test_record_and_downtime_drafts_do_not_mix(session):
    model, _, _ = propose(session)
    record = tools.propose_record("batch 14 oven 2 temperature 180", model)
    assert tools.get_session_state(session)["draft_kind"] == "record"
    assert record["fields"]["machine"] == "Oven 2" and record["ask"] == "rejects"


def test_downtime_draft_is_shown_and_spoken_on_the_tool_response(session):
    queue = LiveRequestQueue()
    conversation = Conversation(session, queue)
    model = SimpleNamespace(state={"live_session_token": session})
    result = tools.log_downtime(WORDS, model)
    socket = Socket()

    async def run():
        await conversation.show_downtime(socket, result)
        await asyncio.sleep(0)
    asyncio.run(run())
    assert conversation.visible_id == result["draft_id"]
    assert socket.sent[0]["name"] == "log_downtime"
    assert "Speak this read-back" in queue._queue.get_nowait().content.parts[0].text
