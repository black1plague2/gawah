"""HTTP validation only; Owner Analyst orchestration lives behind one interface."""
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from .. import config
from ..auth import require_role
from ..agents import analyst
from ..tenancy import legacy_station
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
    lang: Literal["en", "hi"] = "en"


@router.post("/api/analyst/handover")
async def handover(body: HandoverRequest, request: Request, _: str = Depends(require_role("supervisor", "owner"))):
    """Five-line shift handover; always answers, from the template when the model cannot be trusted."""
    if refusal := limits.analyst_refusal(request):
        return refusal
    station_id = body.station_id if body.station_id is not None else config.STATION["id"]
    if legacy_station(request, station_id) is None:
        return JSONResponse(status_code=422, content={"error": "unknown_station", "message": "Unknown station."})
    try:
        return await analyst.handover(station_id, body.lang)
    except Exception:
        return JSONResponse(status_code=503, content={"error": "unavailable", "message": "The records could not be read just now. Try again in a moment."})
