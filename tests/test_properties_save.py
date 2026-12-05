"""Stateful property test of the server-held save guard, driven through the same seams the socket uses."""
import asyncio
import os
import tempfile
from types import SimpleNamespace

from google.adk.live.live_request_queue import LiveRequestQueue
from hypothesis import settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule, run_state_machine_as_test

from server.agents import tools
from server.api.ws_live import Conversation
from server.domain.contracts import WitnessResult
from server.store import db, witness_store


class Socket:
    async def send_json(self, data):
        pass


class SaveGuard(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="bolo-prop-")
        os.environ.pop("DATABASE_URL", None)
        self.token = tools.register_session({"station_id": "oven-line", "lang": "hi"})
        self.model = SimpleNamespace(state={"live_session_token": self.token})
        self.conversation = Conversation(self.token, LiveRequestQueue())
        self.counter = 100
        self.batch = None            # batch number of the open draft, if any
        self.old_ids = []            # draft ids that were open earlier
        self.yes_for = set()         # batches the worker said a fresh yes to
        self.expected = {}           # saved batch -> expected photo sha (or None)
        self.witness_sha = None      # witness received while the open draft cycle was open
        self.n_photos = 0

    def teardown(self):
        tools.drop_session(self.token)

    @property
    def state(self):
        return tools.get_session_state(self.token)

    def say(self, text, visible):
        self.conversation.visible_id = visible
        return asyncio.run(self.conversation.answer(Socket(), text))

    @rule()
    def propose(self):
        """A new draft, or a correction that replaces the open one (witness stays with the open cycle)."""
        if self.state.get("draft_id"):
            self.old_ids.append(self.state["draft_id"])
        self.counter += 1
        self.batch = self.counter
        tools.propose_record(f"batch {self.batch} oven 2 temperature 180 rejects 3", self.model)
        assert self.state["draft"]["status"] == "complete"

    @rule()
    def model_calls_confirm_and_save(self):
        before = (self.state.get("confirmed_draft_id"), len(db.query("SELECT id FROM rows")))
        assert tools.confirm("haan", self.model)["error"] == "untrusted_confirmation"
        assert tools.save_record(self.model)["error"] == "untrusted_save"
        assert before == (self.state.get("confirmed_draft_id"), len(db.query("SELECT id FROM rows")))

    @precondition(lambda self: self.batch is not None)
    @rule()
    def worker_haan_fresh(self):
        self.yes_for.add(self.batch)
        assert self.say("haan", self.state["draft_id"])
        self.after_close_if_saved()

    @rule(which=st.integers(0, 5))
    def worker_haan_stale(self, which):
        """A yes for a read-back that is no longer the one on screen changes nothing."""
        visible = self.old_ids[which % len(self.old_ids)] if self.old_ids else None
        if visible is not None and visible == self.state.get("draft_id"):
            return
        rows = len(db.query("SELECT id FROM rows"))
        assert not self.say("haan", visible)
        assert len(db.query("SELECT id FROM rows")) == rows

    @precondition(lambda self: self.batch is not None)
    @rule()
    def worker_nahi(self):
        assert self.say("nahi", self.state["draft_id"])
        self.close(saved=False)

    @precondition(lambda self: self.batch is not None)
    @rule()
    def discard(self):
        tools.confirm("nahi", tools.trusted_context(self.token))
        self.close(saved=False)

    @rule(fresh=st.booleans())
    def witness_arrives(self, fresh):
        """The ws rule: a photo received before the last close is refused."""
        self.n_photos += 1
        closed = self.state.get("last_closed_at", 0.0)
        result = WitnessResult(reading=150, unit="C", legible=True, reason="ok", status="none")
        stored = witness_store.save("oven-line", b"\x89PNG\r\n\x1a\n" + str(self.n_photos).encode(), "png", result,
                                    received_at=closed + (5 if fresh else -5))
        received = witness_store.received_at(stored["witness_id"])
        if received is not None and received >= closed:
            self.state["witness_id"] = stored["witness_id"]
            self.witness_sha = stored["photo_sha256"]
        assert fresh == (self.state.get("witness_id") == stored["witness_id"])

    @rule()
    def close_socket_and_reopen(self):
        """Closing drops the session; a new socket starts clean and cannot reuse the old draft."""
        tools.drop_session(self.token)
        self.token = tools.register_session({"station_id": "oven-line", "lang": "hi"})
        self.model = SimpleNamespace(state={"live_session_token": self.token})
        self.conversation = Conversation(self.token, LiveRequestQueue())
        self.batch, self.old_ids, self.witness_sha = None, [], None

    def after_close_if_saved(self):
        if self.state.get("draft_id") is None:
            self.expected[self.batch] = self.witness_sha
            self.close(saved=True)

    def close(self, saved):
        self.batch, self.witness_sha = None, None

    def live_rows(self):
        return [r for r in db.query("SELECT * FROM rows WHERE source = 'live'")]

    @invariant()
    def rows_match_exactly_the_confirmed_drafts(self):
        saved = [r["batch_no"] for r in self.live_rows()]
        assert len(saved) == len(set(saved)), "a draft was saved twice"
        assert set(saved) <= self.yes_for, "a row was saved without a fresh worker yes for it"
        assert set(saved) == set(self.expected)

    @invariant()
    def witness_only_from_the_cycle_that_received_it(self):
        for row in self.live_rows():
            assert row["photo_sha256"] == self.expected[row["batch_no"]]


def test_save_guard_state_machine():
    run_state_machine_as_test(SaveGuard, settings=settings(max_examples=50, stateful_step_count=25, deadline=None))
