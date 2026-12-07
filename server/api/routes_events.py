"""POST /api/events and GET /api/stats (package 7): the first-try figure and the end-of-shift summary."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from .. import config
from ..auth import require_role
from ..store import db, events
from ..tenancy import current_factory_id, legacy_station
from . import limits
from ..domain.contracts import ErrorBody, EventIn, StatsResponse

router = APIRouter()


def _invalid(message: str) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": "invalid_event", "message": message})


@router.post("/api/events", status_code=204, responses={422: {"model": ErrorBody}})
def add_event(data: EventIn, request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    if refusal := limits.write_refusal(request):
        return refusal
    if db.table_full("events"):
        return JSONResponse(status_code=429, content={"error": "full", "message": "The demo log is full"})
    if legacy_station(request, data.station_id) is None:
        return _invalid(f"unknown station: {data.station_id}")
    if data.kind == "discarded" and data.first_try:
        return _invalid("a discarded attempt cannot be a first try")
    events.add_event(data.station_id, data.kind, data.first_try, data.engine, data.lang, current_factory_id(request))


@router.get("/api/stats", response_model=StatsResponse, responses={404: {"model": ErrorBody}})
def stats(request: Request, date: Optional[date] = None, station_id: str = config.STATION["id"],
          _: str = Depends(require_role("worker", "supervisor", "owner"))):
    if legacy_station(request, station_id) is None:
        return JSONResponse(status_code=404, content={"error": "unknown_station", "message": station_id})
    if events.out_of_bounds(date):
        return JSONResponse(status_code=422, content={"error": "invalid_range", "message": "date must be within 2000 to 2100"})
    return events.stats(station_id, date or events.today(), current_factory_id(request))
