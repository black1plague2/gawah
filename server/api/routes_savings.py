"""Editable monthly savings; route mounting belongs to the integrator."""
import json
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from .. import config
from ..auth import require_role
from ..domain.contracts import SavingsInputs, SavingsResponse
from ..store import events, savings
from ..tenancy import current_factory_id, legacy_station

router = APIRouter()


@router.get("/api/savings", response_model=SavingsResponse)
def estimate(request: Request, response: Response, station_id: str = config.STATION["id"],
             from_date: date | None = Query(None, alias="from"),
             to_date: date | None = Query(None, alias="to"),
             _: str = Depends(require_role("supervisor", "owner"))):
    station = legacy_station(request, station_id)
    if station is None:
        return JSONResponse(status_code=404, content={"error": "unknown_station", "message": station_id})
    if events.out_of_bounds(from_date, to_date):
        return JSONResponse(status_code=422, content={"error": "invalid_range", "message": "dates must be within 2000 to 2100"})
    last = to_date or events.today()
    first = from_date or last
    if last < first:
        return JSONResponse(status_code=422, content={"error": "invalid_range", "message": "to is before from"})
    overrides = {key: request.query_params[key] for key in SavingsInputs.model_fields
                 if key in request.query_params}
    try:
        result, provenance = savings.estimate(station, first, last, overrides, current_factory_id(request))
    except (ValidationError, ValueError):
        return JSONResponse(status_code=422, content={"error": "invalid_savings",
                            "message": "Savings inputs must be finite numbers within their allowed ranges"})
    response.headers["X-Gawah-Savings-Assumptions"] = json.dumps(station["savings_assumptions"], ensure_ascii=True)
    for key, value in provenance.items():
        response.headers[key] = str(value)
    return result
