"""POST and GET /api/rows (PRD 3.4), stored in SQLite through server/store/db.py."""
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import config
from ..auth import require_role, reviewer_name
from ..accuracy import log as accuracy_log, phrases as accuracy_phrases
from ..domain import parser
from ..registers import builtin, idempotency, store as register_store
from ..store import db, witness_store, reviews, events
from ..tenancy import current_factory_id, current_user_id, legacy_station
from . import limits
from ..domain.contracts import ErrorBody, Row, RowIn, RowsResponse

router = APIRouter()


class ReviewedRow(Row):
    review: reviews.ReviewSummary | None = None


class ReviewedRowsResponse(RowsResponse):
    rows: list[ReviewedRow]


class ReviewsResponse(BaseModel):
    reviews: list[reviews.Review]

RANGES = {"batch_no": (1, 9999), "temperature_c": (0, 400), "rejects": (0, 1000)}


def _render(row: dict) -> dict:
    """What a repeated request gets back: exactly what the first one got."""
    return jsonable_encoder(ReviewedRow.model_validate({**row, "review": None}))


def _replay(again: idempotency.Replay) -> JSONResponse:
    return JSONResponse(status_code=again.status_code, content=again.body, headers={"Idempotent-Replay": "true"})


def _invalid(message: str) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": "invalid_row", "message": message})


@router.post("/api/rows", response_model=ReviewedRow, status_code=201, responses={422: {"model": ErrorBody}})
def add_row(data: RowIn, request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    """Save a production row. Send an `Idempotency-Key` header to make a retry safe: a repeat gets the first answer
    back (header `Idempotent-Replay: true`) and nothing new is saved."""
    factory_id = current_factory_id(request)
    try:
        key = idempotency.key_from(request)
    except ValueError as exc:
        return JSONResponse(status_code=422, content={"error": "invalid_idempotency_key", "message": str(exc)})
    if key and (again := idempotency.lookup(factory_id, "rows", key)):
        return _replay(again)
    if refusal := limits.write_refusal(request, signed_bucket=True):
        return refusal
    if db.rows_full():
        return JSONResponse(status_code=429, content={"error": "full", "message": "The demo log is full"})
    if data.source == "seed":
        return _invalid("source seed is reserved for server-side demo data")
    station = legacy_station(request, data.station_id)
    if station is None:
        return _invalid(f"unknown station: {data.station_id}")
    machines = [m["name"] for m in station["machines"]]
    if data.machine not in machines:
        return _invalid(f"unknown machine: {data.machine} (expected {' or '.join(machines)})")
    for field, (low, high) in RANGES.items():
        value = getattr(data, field)
        if not low <= value <= high:
            return _invalid(f"{field} {value} is outside {low} to {high}")
    attached = {}
    if data.witness_id is not None:
        try:
            attached = witness_store.claim(data.witness_id, data.station_id, data.temperature_c)
        except ValueError:
            return _invalid("unknown or invalid witness ID")
    try:
        row = db.add_row(station, data.model_dump(exclude={"station_id", "witness_id"}), **attached,
                         factory_id=factory_id, idempotency_key=key, render=_render)
    except idempotency.Replay as again:  # a twin request with this key saved first
        if data.witness_id is not None:
            witness_store.release(data.witness_id)
        return _replay(again)
    except BaseException:
        if data.witness_id is not None:
            witness_store.release(data.witness_id)
        raise
    if data.source in ("mic_browser", "live", "sample") and data.transcript:
        proposed = parser.parse(data.transcript, station, factory_id=factory_id)["fields"]
        final = {
            "batch_no": row["batch_no"],
            "machine": row["machine"],
            "temperature_c": row["temperature_c"],
            "rejects": row["rejects"],
        }
        saved_log = accuracy_log.record_correction(
            factory_id,
            row_id=row["id"],
            register_id=builtin.PRODUCTION_ID,
            template_version=builtin.PRODUCTION.version,
            station_id=data.station_id,
            worker_id=current_user_id(request),
            transcript=data.transcript,
            proposed_values=proposed,
            final_values=final,
        )
        legacy_st = register_store._legacy_station(station)
        tpl = builtin.for_station(builtin.PRODUCTION, legacy_st)
        accuracy_phrases.record_phrases_from_correction(
            factory_id, tpl, legacy_st, data.transcript, saved_log["changed_fields"], final
        )
    return row


@router.get("/api/rows", response_model=ReviewedRowsResponse)
def list_rows(request: Request, after_id: int = 0, limit: int = Query(200, ge=1, le=200),
              _: str = Depends(require_role("worker", "supervisor", "owner"))):  # audit SEC-1: -1 returned every row
    return {"rows": reviews.attach(db.list_rows(after_id, limit, current_factory_id(request))),
            "server_time": db.iso(db.now())}


@router.post("/api/rows/{row_id}/review", response_model=reviews.Review,
             responses={404: {"model": ErrorBody}, 409: {"model": ErrorBody}, 422: {"model": ErrorBody}})
def review_row(row_id: int, data: reviews.ReviewIn, request: Request,
               _: str = Depends(require_role("supervisor", "owner"))):
    if refusal := limits.write_refusal(request):
        return refusal
    data = data.model_copy(update={"reviewer": reviewer_name(request, data.reviewer)})
    try:
        return reviews.create(row_id, data, current_factory_id(request))
    except reviews.ReviewError as exc:
        return JSONResponse(status_code=exc.status_code, content={"error": "invalid_review", "message": str(exc)})


class EntryReviewRequest(BaseModel):
    decision: reviews.EntryDecision
    reviewer: str = ""  # only used when nobody is signed in (demo); a signed-in reviewer comes from the session
    note: str | None = None
    field_key: str | None = None


def submit_entry_review(request: Request, entry_id: int, *, decision: str, reviewer: str | None,
                        note: str | None = None, field_key: str | None = None):
    """The one place a register entry is reviewed. /api/entries/{id}/review calls it, and so does the older
    /api/accuracy/entries/{id}/review alias."""
    if refusal := limits.write_refusal(request):
        return refusal
    try:
        return reviews.resolve_entry(
            current_factory_id(request),
            entry_id,
            decision=decision,
            reviewer=reviewer_name(request, reviewer),
            note=note,
            field_key=field_key,
        )
    except reviews.ReviewError as exc:
        return JSONResponse(status_code=exc.status_code, content={"error": "invalid_review", "message": str(exc)})


@router.post("/api/entries/{entry_id}/review",
             responses={404: {"model": ErrorBody}, 409: {"model": ErrorBody}, 422: {"model": ErrorBody}})
def review_entry(entry_id: int, data: EntryReviewRequest, request: Request,
                 _: str = Depends(require_role("supervisor", "owner"))):
    return submit_entry_review(request, entry_id, decision=data.decision, reviewer=data.reviewer,
                               note=data.note, field_key=data.field_key)


@router.get("/api/reviews", response_model=ReviewsResponse)
def list_reviews(request: Request, from_date: date | None = Query(None, alias="from"),
                 to_date: date | None = Query(None, alias="to"),
                 _: str = Depends(require_role("worker", "supervisor", "owner"))):
    if events.out_of_bounds(from_date, to_date):
        return JSONResponse(status_code=422, content={"error": "invalid_range", "message": "Dates are out of range"})
    last = to_date or events.today()
    first = from_date or last
    if last < first:
        return JSONResponse(status_code=422, content={"error": "invalid_range", "message": "to is before from"})
    return {"reviews": reviews.between(config.STATION["id"], first, last, current_factory_id(request))}
