"""Pydantic models for every request and response in PRD section 3.4. Frozen: change only through the integrator."""
from datetime import date
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, Field, StringConstraints

# Audit SEC-1 and ROB-4: what anyone can send is bounded in size, and audio_url can only name a clip this app serves.
Text = Annotated[str, StringConstraints(max_length=1000)]
AudioUrl = Annotated[str, StringConstraints(pattern=r"^/(audio|samples)/[a-z0-9]{1,64}\.(webm|ogg|m4a|aac|mp3|wav)$")]

FieldName = Literal["batch_no", "machine", "temperature_c", "rejects"]
WitnessStatus = Literal["match", "mismatch", "unreadable", "none"]
PhotoUrl = Annotated[str, StringConstraints(pattern=r"^/photos/[a-z0-9]{1,64}\.(jpg|jpeg|png|webp)$")]
ReasonCode = Literal["mould_change", "breakdown", "no_material", "power_cut", "cleaning", "no_operator", "quality_hold", "other"]

Source = Literal["mic_browser", "live", "photo", "sample", "typed", "manual", "seed"]


class ErrorBody(BaseModel):
    error: str
    message: str


class Fields(BaseModel):
    batch_no: Optional[int] = None
    machine: Optional[str] = None
    temperature_c: Optional[int] = None
    rejects: Optional[int] = None


class Say(BaseModel):
    hi: str
    roman: str
    text: Optional[str] = None  # the words to speak, in the script of `lang`; `hi` is its old name and holds the same
    lang: Optional[str] = None  # locale of `text`, e.g. "mr-IN". Both are sent when the request names a `lang`.


class Flags(BaseModel):
    temp_out_of_limit: bool = False
    rejects_over_limit: bool = False


class Problem(BaseModel):
    field: FieldName
    value: Union[int, str]
    reason: Literal["impossible", "unknown_machine"]


class Suggest(BaseModel):
    field: Literal["machine"] = "machine"
    value: str


class ParseRequest(BaseModel):
    station_id: str
    text: Text = ""
    draft: Optional[Fields] = None
    expect: Optional[FieldName] = None
    lang: str = "hi"  # a language pack code from /api/config `languages`


class ParseResponse(BaseModel):
    status: Literal["complete", "need_field", "confirm_machine", "not_understood", "no_speech"]
    fields: Fields
    ask: Optional[FieldName] = None
    suggest: Optional[Suggest] = None
    problems: list[Problem] = []
    flags: Flags = Flags()
    say: Say
    hint: Optional[Literal["wrong_language"]] = None  # sent when the request names a `lang`


class ConfirmRequest(BaseModel):
    text: Text = ""
    lang: str = "hi"


class ConfirmResponse(BaseModel):
    answer: Literal["yes", "no", "unclear"]


class RowIn(BaseModel):
    station_id: str
    batch_no: int
    machine: str
    temperature_c: int
    rejects: int
    transcript: Text = ""
    source: Source
    audio_url: Optional[AudioUrl] = None  # an app-served clip
    witness_id: Optional[Annotated[str, StringConstraints(min_length=1, max_length=64)]] = None
    # Witness, photo metadata and hashes are set only by server code.


class Row(BaseModel):
    id: int
    created_at: str  # ISO 8601 UTC, e.g. 2026-11-28T09:15:02Z
    station_id: str
    station_name: str
    operator: str
    batch_no: int
    machine: str
    temperature_c: int
    rejects: int
    temp_out_of_limit: bool
    rejects_over_limit: bool
    transcript: str
    source: str  # historical provenance is preserved; RowIn enforces the current Source vocabulary
    audio_url: Optional[str] = None
    photo_url: Optional[str] = None
    photo_sha256: Optional[str] = None
    witness_reading: Optional[int] = None
    witness_status: WitnessStatus = "none"
    needs_review: bool = False
    seal_hash: Optional[str] = None
    prev_hash: Optional[str] = None


class RowsResponse(BaseModel):
    rows: list[Row]  # newest first
    server_time: str


# ---- Package 7: first-try events, stats with the end-of-shift summary, audit export ----
Engine = Literal["browser", "live", "sample", "typed"]


class EventIn(BaseModel):
    """POST /api/events: one finished attempt, sent by the operator screen after a save or a discard."""
    kind: Literal["saved", "discarded"]
    first_try: bool
    engine: Engine
    lang: Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}-[A-Z]{2}$")]  # BCP-47
    station_id: str


class Tally(BaseModel):
    attempts: int
    saved: int
    first_try: int
    discarded: int
    first_try_share: Optional[float] = None  # first_try / attempts; null when there are no attempts


class OutOfLimit(BaseModel):
    batch_no: int
    machine: str
    field: Literal["temperature_c", "rejects"]
    value: int


class ShiftSummary(BaseModel):
    batches: int
    out_of_limit: list[OutOfLimit]  # oldest first; a row with both flags appears twice
    rejects_by_machine: dict[str, int]  # every machine of the station, in station order
    last_log_at: Optional[str] = None  # ISO 8601 UTC


class StatsResponse(BaseModel):
    """GET /api/stats?date=YYYY-MM-DD: one day in Asia/Kolkata."""
    date: str
    station_id: str
    total: Tally
    by_engine: dict[str, Tally]
    by_lang: dict[str, Tally]
    shift: ShiftSummary


class RowsRangeResponse(BaseModel):
    """GET /api/rows.json?from=&to=: the rows behind the CSV and the print view, oldest first."""
    from_date: str
    to_date: str
    rows: list[Row]


class DowntimeIn(BaseModel):
    station_id: str
    machine: str
    minutes: int = Field(ge=1, le=1440)
    reason_code: ReasonCode
    transcript: Text = ""
    source: Source


class Downtime(DowntimeIn):
    id: int
    created_at: str
    seal_hash: Optional[str] = None
    prev_hash: Optional[str] = None


class WitnessResult(BaseModel):
    reading: Optional[int] = None
    unit: str = "C"
    scale_min: Optional[float] = None
    scale_max: Optional[float] = None
    legible: bool
    reason: str
    status: WitnessStatus


class SavingsInputs(BaseModel):
    """Monthly assumptions. Percentages are fractions (0.018 means 1.8%)."""
    output_value_inr: float = Field(0, ge=0)
    baseline_loss_pct: float = Field(0, ge=0, le=1)
    share_avoided: float = Field(0, ge=0, le=1)
    cost_factor: float = Field(1, ge=0, le=1)
    downtime_hours: float = Field(0, ge=0)
    share_recovered: float = Field(0, ge=0, le=1)
    contribution_per_hour_inr: float = Field(0, ge=0)
    operators: int = Field(0, ge=0)
    shifts: int = Field(0, ge=0)
    days: int = Field(0, ge=0)
    paper_minutes: float = Field(0, ge=0)
    gawah_minutes: float = Field(0, ge=0)
    labour_rate_inr: float = Field(0, ge=0)
    supervisor_hours_per_day: float = Field(0, ge=0)
    supervisor_rate_inr: float = Field(0, ge=0)


class SavingsLine(BaseModel):
    key: Literal["A", "B", "C", "D"]
    label: str
    value_inr: float
    inputs: SavingsInputs


class SavingsResponse(BaseModel):
    from_date: date
    to_date: date
    lines: list[SavingsLine]
    total_inr: float
    low_inr: float
    high_inr: float


class SealVerify(BaseModel):
    ok: bool
    checked: int = Field(ge=0)
    broken_at: Optional[int] = None
    broken_kind: Literal["row", "downtime"] | None = None
