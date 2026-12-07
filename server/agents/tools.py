"""Live conversation tools over the parser and record store.

Session state is server-owned. Reassign values so ADK records their deltas.
"""
import time
from uuid import uuid4
from types import SimpleNamespace

from google.adk.tools.tool_context import ToolContext

from .. import config
from ..accuracy import consent as accuracy_consent, log as accuracy_log, phrases as accuracy_phrases
from ..domain import parser
from ..domain.parser import downtime as downtime_parser
from ..domain.contracts import DowntimeIn, RowIn
from ..registers import builtin, entries as register_entries, store as register_store, voice as register_voice
from ..store import db, events, witness_store
from . import live_agent, witness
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


def _begin_accuracy_draft(state, proposed: dict | None, *, reset: bool = False) -> None:
    if reset or state.get("accuracy_started_at") is None:
        state["accuracy_started_at"] = time.monotonic()
        state["accuracy_proposed"] = accuracy_log.clean_values(proposed)
    if state.get("input_source") != "typed":
        state["accuracy_had_voice"] = True


def _elapsed_s(state) -> float | None:
    started = state.get("accuracy_started_at")
    return max(0.0, round(time.monotonic() - started, 3)) if started is not None else None


def propose_record(utterance: str, tool_context: ToolContext) -> dict:
    """Parse the worker's exact words; return the question or read-back to speak."""
    state = _state(tool_context)
    if state.get("register_session"):
        return _propose_entry(state, utterance)
    previous = state.get("draft") or {}
    was_downtime = state.get("draft_kind") == "downtime"
    if was_downtime:  # a record never continues a downtime draft
        previous, state["expect"] = {}, None
    result = parser.parse(
        utterance, config.get_station(state["station_id"]),
        draft=previous.get("fields"), expect=state.get("expect"), lang=state.get("lang", "hi"),
        factory_id=state.get("factory_id", "default"),
    )
    _set_draft(state, result)
    _begin_accuracy_draft(state, result.get("fields"), reset=was_downtime)
    state["transcript"] = " ".join(filter(None, [state.get("transcript", ""), utterance]))[-1000:]
    return result


def _propose_entry(state, utterance):
    """The register-driven version of propose_record: the station's register decides the fields."""
    reg = state["register_session"]
    continuing = state.get("draft_kind") == "entry"
    result = register_voice.parse(
        reg["template"], reg["station"], utterance, draft=(state.get("draft") or {}).get("values") if continuing else None,
        expect=state.get("expect") if continuing else None, lang=state.get("lang", "hi"),
        attachments=state.get("attachments"), factory_id=reg["factory_id"])
    _set_draft(state, result, kind="entry")
    _begin_accuracy_draft(state, result.get("values"), reset=not continuing)
    state["transcript"] = " ".join(filter(None, [state.get("transcript", "") if continuing else "", utterance]))[-1000:]
    return result


def _save_entry(state):
    """Save the confirmed register draft through the same entry engine as POST /api/entries."""
    reg = state["register_session"]
    template, draft_id = reg["template"], state["draft_id"]
    values = state["draft"]["values"]
    witnesses = {}
    if state.get("witness_id"):  # the one uploaded dial photo belongs to the first dial field that has a value
        dial = next((f.key for f in template.dial_fields() if f.key in values), None)
        if dial:
            witnesses[dial] = state["witness_id"]
    source = _entry_source(state)
    had_voice = bool(state.get("accuracy_had_voice") or state.get("accuracy_audio_pcm"))
    prompt_ver = state.get("prompt_version") or live_agent.prompt_version(
        template, reg["station"], factory_id=reg["factory_id"]
    )
    data = dict(
        register_id=template.id, register_version=template.version, station_id=reg["station"]["id"],
        values=values, source=source, transcript=state.get("transcript", ""),
        proposed_values=state.get("accuracy_proposed") if (source == "voice" or had_voice) else None,
        duration_s=_elapsed_s(state), prompt_version=prompt_ver, lang=state.get("lang", "hi"),
    )
    try:
        try:
            entry = register_entries.create(reg["factory_id"], register_entries.EntryIn(**data, witnesses=witnesses),
                                            worker_id=reg.get("worker_id"))
        except register_entries.EntryError as exc:
            if not witnesses or "witness" not in exc.message:
                raise
            entry = register_entries.create(reg["factory_id"], register_entries.EntryIn(**data),  # photo gone: no witness
                                            worker_id=reg.get("worker_id"))
    except register_entries.EntryError as exc:
        return {"error": exc.error, "message": exc.message}
    pcm = state.get("accuracy_audio_pcm")
    if pcm:
        rows = db.query("SELECT id FROM correction_logs WHERE factory_id = ? AND entry_id = ? ORDER BY id DESC LIMIT 1",
                        (reg["factory_id"], entry.id))
        log_id = rows[0]["id"] if rows else None
        accuracy_consent.save_audio(
            reg["factory_id"], accuracy_consent.pcm16_to_wav(bytes(pcm)), mime_type="audio/wav",
            station_id=reg["station"]["id"], register_id=template.id,
            transcript=state.get("transcript", ""), log_id=log_id, entry_id=entry.id,
        )
    state["saved_draft_ids"] = [*state.get("saved_draft_ids", []), draft_id]
    _reset_draft(state)
    return entry.model_dump(mode="json")


def _entry_source(state) -> str:
    return "typed" if state.get("input_source") == "typed" else "voice"


def _set_draft(state, result, kind="record"):
    result["draft_id"] = uuid4().hex
    state["draft_kind"] = kind
    state["draft"] = result
    state["draft_id"] = result["draft_id"]
    state["confirmed_draft_id"] = None
    state["expect"] = result["ask"]


def _reset_draft(state):
    for key in ("draft", "draft_id", "draft_kind", "confirmed_draft_id", "expect", "witness_id",
                "accuracy_started_at", "accuracy_proposed", "accuracy_audio_pcm", "accuracy_had_voice"):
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
        if state.get("draft") is not None and state.get("draft_kind") != "downtime":
            reg = state.get("register_session")
            factory_id = reg["factory_id"] if reg else state.get("factory_id", "default")
            tpl = reg["template"] if reg else builtin.PRODUCTION
            st_id = reg["station"]["id"] if reg else state.get("station_id", "")
            worker = reg.get("worker_id") if reg else None
            accuracy_log.record_discarded(
                factory_id,
                register_id=tpl.id,
                template_version=tpl.version,
                prompt_version=state.get("prompt_version") or "",
                station_id=st_id,
                worker_id=worker,
                transcript=state.get("transcript", ""),
                proposed_values=state.get("accuracy_proposed"),
                nahi_count=1,
                duration_s=_elapsed_s(state),
            )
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
    if state.get("register_session"):
        return _save_entry(state)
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
    station = config.get_station(row_in.station_id)
    factory_id = state.get("factory_id", "default")
    try:
        row = db.add_row(station, row_in.model_dump(exclude={"station_id"}), **attached, factory_id=factory_id)
    except BaseException:
        if witness_id:
            witness_store.release(witness_id)
        raise
    if _source(state) == "live" or state.get("accuracy_had_voice") or state.get("accuracy_audio_pcm"):
        final = {"batch_no": row["batch_no"], "machine": row["machine"],
                 "temperature_c": row["temperature_c"], "rejects": row["rejects"]}
        saved_log = accuracy_log.record_correction(
            factory_id,
            row_id=row["id"],
            register_id=builtin.PRODUCTION_ID,
            template_version=builtin.PRODUCTION.version,
            prompt_version=state.get("prompt_version") or live_agent.prompt_version(factory_id=factory_id),
            station_id=row_in.station_id,
            transcript=state.get("transcript", ""),
            proposed_values=state.get("accuracy_proposed"),
            final_values=final,
            duration_s=_elapsed_s(state),
        )
        legacy_st = register_store._legacy_station(station)
        tpl = builtin.for_station(builtin.PRODUCTION, legacy_st)
        accuracy_phrases.record_phrases_from_correction(
            factory_id, tpl, legacy_st, state.get("transcript", ""),
            saved_log["changed_fields"], final, lang=state.get("lang", "hi"),
        )
        pcm = state.get("accuracy_audio_pcm")
        if pcm:
            accuracy_consent.save_audio(
                factory_id, accuracy_consent.pcm16_to_wav(bytes(pcm)), mime_type="audio/wav",
                station_id=row_in.station_id, register_id=builtin.PRODUCTION_ID,
                transcript=state.get("transcript", ""), log_id=saved_log["id"], row_id=row["id"],
            )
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
    if state.get("register_session"):
        return {"error": "not_available", "message": "This station keeps a register without a downtime tool."}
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
    if state.get("register_session"):
        return _check_entry_dial(state)
    fields = (state.get("draft") or {}).get("fields") or {}
    if not state.get("witness_id"):
        return {"status": "not_available"}
    try:
        return witness.check_dial_for_session(
            {"station_id": state["station_id"], "witness_id": state["witness_id"],
             "draft": {"temperature_c": fields.get("temperature_c")}})
    except ValueError:
        return {"status": "not_available"}


def _check_entry_dial(state) -> dict:
    reg = state["register_session"]
    values = (state.get("draft") or {}).get("values") or {}
    field = next((f for f in reg["template"].dial_fields() if f.key in values), None)
    if field is None or not state.get("witness_id"):
        return {"status": "not_available"}
    try:
        attached = witness_store.resolve(state["witness_id"], reg["station"]["id"], values[field.key],
                                         reg["factory_id"], field)
    except ValueError:
        return {"status": "not_available"}
    return {"result": attached["witness"].model_dump(), "photo_url": attached["photo_url"]}


def shift_status(tool_context: ToolContext) -> dict:
    """Return this station's existing shift summary for today in India."""
    state = _state(tool_context)
    if reg := state.get("register_session"):
        today = events.today()
        found = register_store.list_entries(reg["factory_id"], station_id=reg["station"]["id"], first=today, last=today)
        return {"entries_today": len(found), "needs_review": sum(1 for e in found if e["status"] == "needs_review")}
    return events.stats(state["station_id"], events.today())["shift"]
