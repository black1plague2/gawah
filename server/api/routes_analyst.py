"""HTTP validation only; Owner Analyst orchestration lives behind one interface."""
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from .. import config
from ..auth import require_role
from ..agents import analyst
from ..registers import store as register_store
from ..tenancy import current_factory_id, legacy_station
from . import limits

router = APIRouter()


class AnalystQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    station_id: str | None = Field(default=None, max_length=100)

    @field_validator("question")
    @classmethod
    def nonempty(cls, value):
        if not value.strip():
            raise ValueError("Question must not be empty")
        return value.strip()


@router.post("/api/analyst")
async def ask(body: AnalystQuestion, request: Request, _: str = Depends(require_role("supervisor", "owner"))):
    if refusal := limits.analyst_refusal(request):
        return refusal
    station_id = body.station_id if body.station_id is not None else config.STATION["id"]
    if legacy_station(request, station_id) is None:
        return JSONResponse(status_code=422, content={"error": "unknown_station", "message": "Unknown station."})
    try:
        return await analyst.answer(body.question, station_id)
    except analyst.Unavailable as exc:
        return JSONResponse(status_code=503, content={"error": "analyst_unavailable", "message": str(exc)})


class HandoverRequest(BaseModel):
    station_id: str | None = Field(default=None, max_length=100)
    register_id: str | None = Field(default=None, max_length=64)
    lang: Literal["en", "hi"] = "en"


@router.post("/api/analyst/handover")
async def handover(body: HandoverRequest, request: Request, _: str = Depends(require_role("supervisor", "owner"))):
    """Five-line shift handover; always answers, from the template when the model cannot be trusted."""
    if refusal := limits.analyst_refusal(request):
        return refusal
    factory_id = current_factory_id(request)
    if body.station_id is not None:
        if register_store.get_station(factory_id, body.station_id) is None:
            return JSONResponse(status_code=422, content={"error": "unknown_station", "message": "Unknown station."})
        station_id = body.station_id
    elif factory_id == "default":
        station_id = config.STATION["id"]
    else:
        stations = register_store.list_stations(factory_id)
        station_id = stations[0]["id"] if stations else None
    if body.register_id is not None and register_store.get_register(factory_id, body.register_id) is None:
        return JSONResponse(status_code=422, content={"error": "unknown_register", "message": "Unknown register."})
    try:
        return await analyst.handover(station_id, body.lang, factory_id=factory_id, register_id=body.register_id)
    except Exception:
        return JSONResponse(status_code=503, content={"error": "unavailable", "message": "The records could not be read just now. Try again in a moment."})
