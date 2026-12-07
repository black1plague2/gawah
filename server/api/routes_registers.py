"""Registers, stations and entries: the HTTP side of the register engine. Thin: the rules live in server/registers/."""
from datetime import date
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints, ValidationError

from ..auth import require_role
from ..domain.contracts import ErrorBody
from ..registers import builtin, entries, idempotency, store
from ..registers.template import RegisterTemplate, Slug, first_error
from ..store import db, events
from ..tenancy import current_factory_id, current_user_id
from . import limits

router = APIRouter()


def _error(status: int, error: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error, "message": message})


def replay_response(replay: idempotency.Replay) -> JSONResponse:
    return JSONResponse(status_code=replay.status_code, content=replay.body, headers={"Idempotent-Replay": "true"})


# ---- registers ----

@router.get("/api/registers")
def list_registers(request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    templates = store.visible_registers(current_factory_id(request))
    return {"registers": [t.model_dump(mode="json") | {"builtin": t.id in builtin.BUILTIN} for t in templates]}


@router.get("/api/registers/{register_id}", responses={404: {"model": ErrorBody}})
def get_register(register_id: str, request: Request, version: Optional[int] = Query(None, ge=1),
                 _: str = Depends(require_role("worker", "supervisor", "owner"))):
    template = store.get_register(current_factory_id(request), register_id, version)
    if template is None:
        return _error(404, "unknown_register", register_id)
    return template.model_dump(mode="json") | {"builtin": template.id in builtin.BUILTIN}


@router.post("/api/registers", status_code=201, responses={422: {"model": ErrorBody}})
async def save_register(request: Request, _: str = Depends(require_role("owner"))):
    """Publish a template. A new id starts at version 1; an id that exists gets the next version. Old entries keep
    the version they were made under."""
    if refusal := limits.write_refusal(request):
        return refusal
    try:
        template = RegisterTemplate.model_validate(await request.json())
        saved = store.save_register(current_factory_id(request), template)
    except ValidationError as exc:
        return _error(422, "invalid_register", first_error(exc))
    except (ValueError, store.RegisterError) as exc:  # unreadable JSON, or a built-in id
        return _error(422, "invalid_register", str(exc))
    return saved.model_dump(mode="json")


# ---- stations ----

class StationIn(BaseModel):
    id: Slug
    name: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    name_hi: Annotated[str, StringConstraints(max_length=80)] = ""
    machines: list[dict[str, str]] = Field(default_factory=list, max_length=60)
    register_ids: list[Slug] = Field(min_length=1, max_length=20)


def _station_view(factory_id: str, station: dict) -> dict:
    registers = [t for rid in station["register_ids"] if (t := store.template_for_station(factory_id, station, rid))]
    return {"id": station["id"], "name": station["name"], "name_hi": station["name_hi"],
            "machines": station["machines"], "register_ids": station["register_ids"],
            "registers": [t.model_dump(mode="json") for t in registers],
            "register": registers[0].model_dump(mode="json") if registers else None}


@router.get("/api/stations")
def list_stations(request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    factory_id = current_factory_id(request)
    return {"stations": [_station_view(factory_id, s) for s in store.list_stations(factory_id)]}


@router.get("/api/stations/{station_id}", responses={404: {"model": ErrorBody}})
def get_station(station_id: str, request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    """The station, its machines, and its register templates (`register` is the first one)."""
    factory_id = current_factory_id(request)
    station = store.get_station(factory_id, station_id)
    if station is None:
        return _error(404, "unknown_station", station_id)
    return _station_view(factory_id, station)


@router.post("/api/stations", status_code=201, responses={422: {"model": ErrorBody}})
def create_station(data: StationIn, request: Request, _: str = Depends(require_role("owner"))):
    if refusal := limits.write_refusal(request):
        return refusal
    factory_id = current_factory_id(request)
    for machine in data.machines:
        if not {"name"} <= machine.keys() or not set(machine) <= {"name", "name_hi"} or not machine["name"].strip():
            return _error(422, "invalid_station", "each machine needs a name (and may have a name_hi)")
    try:
        station = store.create_station(factory_id, data.model_dump())
    except store.RegisterError as exc:
        return _error(422, "invalid_station", str(exc))
    return _station_view(factory_id, station)


# ---- entries ----

@router.post("/api/entries", response_model=entries.Entry, status_code=201, responses={422: {"model": ErrorBody}})
def add_entry(data: entries.EntryIn, request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    """Save one entry. Send an `Idempotency-Key` header to make a retry safe: a repeat gets the first answer back
    (header `Idempotent-Replay: true`) and nothing new is saved."""
    factory_id = current_factory_id(request)
    try:
        key = idempotency.key_from(request)
    except ValueError as exc:
        return _error(422, "invalid_idempotency_key", str(exc))
    if key and (again := idempotency.lookup(factory_id, "entries", key)):
        return replay_response(again)
    if refusal := limits.write_refusal(request, signed_bucket=True):
        return refusal
    try:
        saved = entries.create(factory_id, data, idempotency_key=key, worker_id=current_user_id(request))
    except idempotency.Replay as again:
        return replay_response(again)
    except entries.EntryError as exc:
        return JSONResponse(status_code=exc.status_code, content=exc.body())
    return saved


class EntriesResponse(BaseModel):
    entries: list[entries.Entry]  # newest first
    server_time: str


@router.get("/api/entries", response_model=EntriesResponse, responses={422: {"model": ErrorBody}})
def list_entries(request: Request, register: Optional[str] = None, station: Optional[str] = None,
                 from_date: Optional[date] = Query(None, alias="from"), to_date: Optional[date] = Query(None, alias="to"),
                 after_id: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=200),
                 _: str = Depends(require_role("worker", "supervisor", "owner"))):
    """Entries of the signed-in factory, newest first. `from` and `to` are whole days in India; give one for
    from-then-on or only-that-day, as in the other exports."""
    if events.out_of_bounds(from_date, to_date):
        return _error(422, "invalid_range", "Dates are out of range")
    if from_date and to_date and to_date < from_date:
        return _error(422, "invalid_range", "to is before from")
    found = store.list_entries(current_factory_id(request), register_id=register, station_id=station,
                               first=from_date, last=to_date or (events.today() if from_date else None),
                               after_id=after_id, limit=limit)
    return {"entries": found, "server_time": db.iso(db.now())}
