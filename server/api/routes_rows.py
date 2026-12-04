"""POST and GET /api/rows (PRD 3.4), stored in SQLite through server/store/db.py."""
from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from .. import config
from ..store import db, witness_store
from ..domain.contracts import ErrorBody, Row, RowIn, RowsResponse

router = APIRouter()

RANGES = {"batch_no": (1, 9999), "temperature_c": (0, 400), "rejects": (0, 1000)}


def _invalid(message: str) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": "invalid_row", "message": message})


@router.post("/api/rows", response_model=Row, status_code=201, responses={422: {"model": ErrorBody}})
def add_row(data: RowIn):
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
            attached = witness_store.resolve(data.witness_id, data.station_id, data.temperature_c)
            witness_store.consume(data.witness_id)
        except ValueError:
            return _invalid("unknown or invalid witness ID")
    try:
        return db.add_row(station, data.model_dump(exclude={"station_id", "witness_id"}), **attached)
    except BaseException:
        if data.witness_id is not None:
            witness_store.release(data.witness_id)
        raise


@router.get("/api/rows", response_model=RowsResponse)
def list_rows(after_id: int = 0, limit: int = Query(200, ge=1, le=200)):  # audit SEC-1: -1 returned every row
    return {"rows": db.list_rows(after_id, limit), "server_time": db.iso(db.now())}
