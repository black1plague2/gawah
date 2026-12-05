"""POST and GET /api/rows (PRD 3.4), stored in SQLite through server/store/db.py."""
from datetime import date

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import config
from ..store import db, witness_store, reviews, events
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


def _invalid(message: str) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": "invalid_row", "message": message})


@router.post("/api/rows", response_model=ReviewedRow, status_code=201, responses={422: {"model": ErrorBody}})
def add_row(data: RowIn, request: Request):
    if refusal := limits.write_refusal(request):
        return refusal
    if db.rows_full():
        return JSONResponse(status_code=429, content={"error": "full", "message": "The demo log is full"})
    if data.source == "seed":
        return _invalid("source seed is reserved for server-side demo data")
    station = config.get_station(data.station_id)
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
        return db.add_row(station, data.model_dump(exclude={"station_id", "witness_id"}), **attached)
    except BaseException:
        if data.witness_id is not None:
            witness_store.release(data.witness_id)
        raise


@router.get("/api/rows", response_model=ReviewedRowsResponse)
def list_rows(after_id: int = 0, limit: int = Query(200, ge=1, le=200)):  # audit SEC-1: -1 returned every row
    return {"rows": reviews.attach(db.list_rows(after_id, limit)), "server_time": db.iso(db.now())}


@router.post("/api/rows/{row_id}/review", response_model=reviews.Review,
             responses={404: {"model": ErrorBody}, 409: {"model": ErrorBody}, 422: {"model": ErrorBody}})
def review_row(row_id: int, data: reviews.ReviewIn, request: Request):
    if refusal := limits.write_refusal(request):
        return refusal
    try:
        return reviews.create(row_id, data)
    except reviews.ReviewError as exc:
        return JSONResponse(status_code=exc.status_code, content={"error": "invalid_review", "message": str(exc)})


@router.get("/api/reviews", response_model=ReviewsResponse)
def list_reviews(from_date: date | None = Query(None, alias="from"),
                 to_date: date | None = Query(None, alias="to")):
    if events.out_of_bounds(from_date, to_date):
        return JSONResponse(status_code=422, content={"error": "invalid_range", "message": "Dates are out of range"})
    last = to_date or events.today()
    first = from_date or last
    if last < first:
        return JSONResponse(status_code=422, content={"error": "invalid_range", "message": "to is before from"})
    return {"reviews": reviews.between(config.STATION["id"], first, last)}
