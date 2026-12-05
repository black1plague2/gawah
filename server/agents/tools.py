"""Live conversation tools over the parser and record store.

Session state is server-owned. Reassign values so ADK records their deltas.
"""
import time
from uuid import uuid4
from types import SimpleNamespace

from google.adk.tools.tool_context import ToolContext

from .. import config
from ..domain import parser
from ..domain.parser import downtime as downtime_parser
from ..domain.contracts import DowntimeIn, RowIn
from ..store import db, events, witness_store
from . import witness
from .guards import save_error


_sessions: dict[str, dict] = {}


def register_session(initial: dict) -> str:
    """Create server-authoritative state for the lifetime of a Live socket."""
    token = uuid4().hex
    _sessions[token] = dict(initial)
    return token


def get_session_state(token: str) -> dict:
    return _sessions[token]


def drop_session(token: str) -> None:
    _sessions.pop(token, None)


def trusted_context(token: str):
    """Context for a server-verified transcript or direct client confirmation."""
    get_session_state(token)
    return SimpleNamespace(state={"live_session_token": token}, trusted_input=True)


def _state(context):
    token = context.state.get("live_session_token")
    return get_session_state(token) if token else context.state


def _untrusted(context):
    return bool(context.state.get("live_session_token")) and not getattr(context, "trusted_input", False)


def _source(state) -> str:
    """Where the words came from: typed on the keyboard, or spoken (a mic or a played clip)."""
    return "typed" if state.get("input_source") == "typed" else "live"


def propose_record(utterance: str, tool_context: ToolContext) -> dict:
    """Parse the worker's exact words; return the question or read-back to speak."""
    state = _state(tool_context)
    previous = state.get("draft") or {}
    if state.get("draft_kind") == "downtime":  # a record never continues a downtime draft
        previous, state["expect"] = {}, None
    result = parser.parse(
        utterance, config.get_station(state["station_id"]),
        draft=previous.get("fields"), expect=state.get("expect"), lang=state.get("lang", "hi"),
    )
    _set_draft(state, result)
    state["transcript"] = " ".join(filter(None, [state.get("transcript", ""), utterance]))[-1000:]
    return result


def _set_draft(state, result, kind="record"):
    result["draft_id"] = uuid4().hex
    state["draft_kind"] = kind
    state["draft"] = result
    state["draft_id"] = result["draft_id"]
    state["confirmed_draft_id"] = None
    state["expect"] = result["ask"]


def _reset_draft(state):
    for key in ("draft", "draft_id", "draft_kind", "confirmed_draft_id", "expect", "witness_id"):
        state[key] = None
    state["transcript"] = ""
    state["last_closed_at"] = time.time()  # a save or discard: older photos must not attach


def confirm(answer_text: str, tool_context: ToolContext) -> dict:
    """Check the worker's exact answer to the last question or read-back."""
    if _untrusted(tool_context):
        return {"error": "untrusted_confirmation", "message": "Wait for the worker's answer."}
    state = _state(tool_context)
    answer = parser.confirm(answer_text, lang=state.get("lang", "hi"))
    state["confirmed_draft_id"] = None
    if answer == "no":
        _reset_draft(state)
        return {"answer": answer, "status": "discarded"}
    draft = state.get("draft") or {}
    if answer == "yes" and draft.get("status") == "confirm_machine":
        fields = {**draft["fields"], "machine": draft["suggest"]["value"]}
        result = parser.parse("", config.get_station(state["station_id"]),
                              draft=fields, lang=state.get("lang", "hi"))
        _set_draft(state, result)
        return {"answer": answer, **result}
    if answer == "yes" and draft.get("status") == "complete":
        state["confirmed_draft_id"] = state.get("draft_id")
    return {"answer": answer, "confirmed_draft_id": state.get("confirmed_draft_id")}


def save_record(tool_context: ToolContext) -> dict:
    """Save the worker-confirmed draft once using the normal record insert."""
    if _untrusted(tool_context):
        return {"error": "untrusted_save", "message": "Wait for the worker's answer."}
    state = _state(tool_context)
    if refusal := save_error(state):
        return refusal
    if db.table_full("downtime" if state.get("draft_kind") == "downtime" else "rows"):
        return {"error": "log_full", "message": "The demo log is full; the record was not saved."}
    draft_id = state["draft_id"]
    if state.get("draft_kind") == "downtime":
        fields = state["draft"]["fields"]
        row = db.add_downtime(DowntimeIn(station_id=state["station_id"], **fields,
                                         transcript=state.get("transcript", ""), source=_source(state)))
        state["saved_draft_ids"] = [*state.get("saved_draft_ids", []), draft_id]
        _reset_draft(state)
        return row
    row_in = RowIn(station_id=state["station_id"], **state["draft"]["fields"],
                   transcript=state.get("transcript", ""), source=_source(state))
    witness_id = state.get("witness_id")
    attached = {}
    if witness_id:
        try:
            attached = witness_store.claim(witness_id, row_in.station_id, row_in.temperature_c)
        except ValueError:  # photo gone or used elsewhere: save the record without a witness
            witness_id = None
    try:
        row = db.add_row(config.get_station(row_in.station_id),
                         row_in.model_dump(exclude={"station_id"}), **attached)
    except BaseException:
        if witness_id:
            witness_store.release(witness_id)
        raise
    state["saved_draft_ids"] = [*state.get("saved_draft_ids", []), draft_id]
    _reset_draft(state)
    return row


ASKS = {
    "machine": ("Kaunsi machine band thi?", "कौन सी मशीन बंद थी?"),
    "minutes": ("Kitne minute band rahi?", "कितने मिनट बंद रही?"),
    "reason_code": ("Kya wajah thi?", "क्या वजह थी?"),
}


def _downtime_say(result, station, lang):
    fields = result["fields"]
    if result["ask"]:
        roman, text = ASKS[result["ask"]]
    else:
        machine = next(m for m in station["machines"] if m["name"] == fields["machine"])
        reason = next(r for r in station["downtime_reasons"] if r["code"] == fields["reason_code"])
        roman = f"{machine['name']}, {fields['minutes']} minute, {reason['label']}. Sahi hai?"
        text = f"{machine.get('name_hi', machine['name'])}, {fields['minutes']} मिनट, {reason['label']}। सही है?"
    return {"hi": text, "roman": roman, "text": text, "lang": parser.PACKS[lang].locale}


def log_downtime(utterance: str, tool_context: ToolContext) -> dict:
    """Parse the worker's exact words as a downtime draft; only the worker's answer saves it."""
    state = _state(tool_context)
    station = config.get_station(state["station_id"])
    lang = state.get("lang", "hi")
    continuing = state.get("draft_kind") == "downtime"
    result = downtime_parser.parse(
        utterance, station, draft=(state.get("draft") or {}).get("fields") if continuing else None,
        expect=state.get("expect") if continuing else None, lang=lang)
    result["problems"] = []
    result["say"] = _downtime_say(result, station, lang)
    _set_draft(state, result, kind="downtime")
    state["transcript"] = " ".join(filter(None, [state.get("transcript", "") if continuing else "", utterance]))[-1000:]
    return result


def check_dial(tool_context: ToolContext) -> dict:
    """Compare the uploaded dial photo with the current draft temperature."""
    state = _state(tool_context)
    fields = (state.get("draft") or {}).get("fields") or {}
    if not state.get("witness_id"):
        return {"status": "not_available"}
    try:
        return witness.check_dial_for_session(
            {"station_id": state["station_id"], "witness_id": state["witness_id"],
             "draft": {"temperature_c": fields.get("temperature_c")}})
    except ValueError:
        return {"status": "not_available"}


def shift_status(tool_context: ToolContext) -> dict:
    """Return this station's existing shift summary for today in India."""
    return events.stats(_state(tool_context)["station_id"], events.today())["shift"]
