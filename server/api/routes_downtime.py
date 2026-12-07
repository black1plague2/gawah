"""Downtime and Pareto HTTP adapters."""
from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from .. import config
from ..auth import require_role
from ..domain.contracts import Downtime, DowntimeIn
from ..store import db, downtime, events
from ..tenancy import current_factory_id, legacy_station
from . import limits

router = APIRouter()


@router.post("/api/downtime", response_model=Downtime, status_code=201)
def add(data: DowntimeIn, request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    if refusal := limits.write_refusal(request):
        return refusal
    if db.table_full("downtime"):
        return JSONResponse(status_code=429, content={"error": "full", "message": "The demo log is full"})
    if data.source == "seed":
        return JSONResponse(status_code=422, content={"error": "invalid_downtime", "message": "source seed is reserved for server-side demo data"})
    station = legacy_station(request, data.station_id)
    if station is None or data.machine not in {m["name"] for m in station["machines"]}:
        return JSONResponse(status_code=422, content={"error": "invalid_downtime", "message": "Unknown station or machine"})
    if data.reason_code not in {reason["code"] for reason in station["downtime_reasons"]}:
        return JSONResponse(status_code=422, content={"error": "invalid_downtime", "message": "Unknown reason"})
    return downtime.add_downtime(data, current_factory_id(request))


@router.get("/api/downtime", response_model=list[Downtime])
def list_records(request: Request, date: date | None = None, station_id: str = config.STATION["id"],
                 _: str = Depends(require_role("worker", "supervisor", "owner"))):
    if events.out_of_bounds(date):
        return JSONResponse(status_code=422, content={"error": "invalid_range", "message": "date must be within 2000 to 2100"})
    if legacy_station(request, station_id) is None:
        return JSONResponse(status_code=404, content={"error": "unknown_station", "message": station_id})
    return downtime.list_downtime(station_id, date or events.today(), current_factory_id(request))


@router.get("/api/pareto")
def pareto(request: Request, date: date | None = None, station_id: str = config.STATION["id"],
           _: str = Depends(require_role("worker", "supervisor", "owner"))):
    if events.out_of_bounds(date):
        return JSONResponse(status_code=422, content={"error": "invalid_range", "message": "date must be within 2000 to 2100"})
    if legacy_station(request, station_id) is None:
        return JSONResponse(status_code=404, content={"error": "unknown_station", "message": station_id})
    return events.pareto(station_id, date or events.today(), current_factory_id(request))
