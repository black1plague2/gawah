"""Save one entry: check it against its register, check any dial photos, run the rules, seal it.

The route and the Live `save_record` tool both call `create`; neither knows how an entry is checked.
"""
from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints

from ..accuracy import log as accuracy_log, phrases as accuracy_phrases
from ..domain.contracts import Text
from ..store import witness_store
from . import engine, idempotency, store, voice

Id = Annotated[str, StringConstraints(min_length=1, max_length=64)]
Timestamp = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")]
WitnessId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class EntryIn(BaseModel):
    register_id: Id
    register_version: Optional[int] = Field(default=None, ge=1)  # the version the phone showed; latest when absent
    station_id: Id
    worker_id: Optional[Id] = None
    values: dict[str, Any]
    witnesses: dict[str, WitnessId] = Field(default_factory=dict)  # dial field key -> HTTP-uploaded photo id
    source: Literal["voice", "typed", "manual", "offline"] = "typed"
    transcript: Text = ""
    client_created_at: Optional[Timestamp] = None  # when a phone made an entry that was sent later; not trusted
    proposed_values: Optional[dict[str, Any]] = None
    nahi_count: int = Field(default=0, ge=0)
    duration_s: Optional[float] = Field(default=None, ge=0)
    prompt_version: Optional[str] = Field(default=None, max_length=64)
    lang: str = Field(default="hi", max_length=12)


class Entry(BaseModel):
    id: int
    register_id: str
    register_version: int
    station_id: str
    worker_id: Optional[str] = None
    values: dict[str, Any]
    status: Literal["saved", "needs_review"]
    flags: list[str]  # ids of the rules this entry broke
    witness: dict[str, dict[str, Any]]  # dial field key -> {photo_url, photo_sha256, reading, status}
    source: str
    transcript: str
    client_created_at: Optional[str] = None
    created_at: str
    seal_hash: Optional[str] = None
    prev_hash: Optional[str] = None


class EntryError(Exception):
    def __init__(self, status_code: int, error: str, message: str, errors: list | None = None):
        super().__init__(message)
        self.status_code, self.error, self.message, self.errors = status_code, error, message, errors or []

    def body(self) -> dict:
        return {"error": self.error, "message": self.message, **({"errors": self.errors} if self.errors else {})}


def _attach_witnesses(factory_id, template, data: EntryIn, clean: dict) -> tuple[dict, list[str]]:
    """Claim each dial photo and compare it with the number. Returns (witness info by field, claimed ids)."""
    info, claimed = {}, []
    try:
        for key, witness_id in data.witnesses.items():
            field = template.field(key)
            if field is None or field.witness != "dial":
                raise EntryError(422, "invalid_entry", f"{key} has no dial photo check")
            if key not in clean:
                raise EntryError(422, "invalid_entry", f"{key} needs a value before its dial photo can be checked")
            try:
                got = witness_store.claim(witness_id, data.station_id, clean[key], factory_id=factory_id, field=field)
            except ValueError:
                raise EntryError(422, "invalid_entry", "unknown or invalid witness ID") from None
            claimed.append(witness_id)
            info[key] = {"photo_url": got["photo_url"], "photo_sha256": got["photo_sha256"],
                         "reading": got["witness"].reading, "status": got["witness"].status}
    except BaseException:
        for witness_id in claimed:
            witness_store.release(witness_id)
        raise
    return info, claimed


def create(factory_id: str, data: EntryIn, *, idempotency_key: str | None = None,
           worker_id: str | None = None) -> Entry:
    """Validate and save. Raises EntryError (422) for a bad entry and idempotency.Replay for a repeated key.
    `worker_id` (the signed-in person) wins over the one in the body."""
    if idempotency_key and (again := idempotency.lookup(factory_id, "entries", idempotency_key)):
        raise again
    station = store.get_station(factory_id, data.station_id)
    if station is None:
        raise EntryError(422, "invalid_entry", f"unknown station: {data.station_id}")
    template = store.template_for_station(factory_id, station, data.register_id, data.register_version)
    if template is None:
        raise EntryError(422, "invalid_entry", f"station {data.station_id} does not keep register "
                                               f"{data.register_id}" + (f" version {data.register_version}" if data.register_version else ""))
    clean, errors = engine.validate_values(template, station, data.values)
    if errors:
        raise EntryError(422, "invalid_entry", errors[0]["message"], errors)
    try:
        witness, claimed = _attach_witnesses(factory_id, template, data, clean)
    except EntryError:
        if idempotency_key and (again := idempotency.lookup(factory_id, "entries", idempotency_key)):
            raise again from None  # a twin request with this key won the photo
        raise
    fired = engine.fired_rules(template, clean)
    entry = {"register_id": template.id, "register_version": template.version, "station_id": station["id"],
             "worker_id": worker_id or data.worker_id, "values": clean,
             "status": engine.entry_status(fired, [w["status"] for w in witness.values()]),
             "flags": [r.id for r in fired], "witness": witness, "source": data.source,
             "transcript": data.transcript, "client_created_at": data.client_created_at}
    correction = None
    if data.source == "voice" or data.proposed_values is not None:
        proposed = (data.proposed_values if data.proposed_values is not None
                    else voice.parse(template, station, data.transcript, lang=data.lang,
                                     factory_id=factory_id)["values"])
        correction = accuracy_log.build_record(
            factory_id,
            register_id=template.id,
            template_version=template.version,
            prompt_version=data.prompt_version or "",
            station_id=station["id"],
            worker_id=worker_id or data.worker_id,
            transcript=data.transcript,
            proposed_values=proposed,
            final_values=clean,
            nahi_count=data.nahi_count,
            duration_s=data.duration_s,
        )
    try:
        saved = store.insert_entry(factory_id, entry, idempotency_key, lambda e: Entry(**e).model_dump(mode="json"),
                                   correction=correction)
    except BaseException:
        for witness_id in claimed:
            witness_store.release(witness_id)
        raise
    if correction is not None and data.transcript:
        changed = accuracy_log.diff_fields(proposed, clean)
        accuracy_phrases.record_phrases_from_correction(
            factory_id, template, station, data.transcript, changed, clean, lang=data.lang
        )
    return Entry(**saved)
