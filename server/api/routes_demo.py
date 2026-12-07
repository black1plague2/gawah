"""POST /api/demo/seed: the /demo page's "Fill a sample shift" button.

Explicit and idempotent: it never runs by itself, and it refuses once today already holds real records."""
import time
from threading import Lock

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from .. import config
from ..auth import require_role
from ..domain import demo_day
from ..domain.contracts import DowntimeIn
from ..store import db, events
from ..tenancy import legacy_station
from . import limits

router = APIRouter()

_lock = Lock()
_seed_lock = Lock()
_last: dict[str, float] = {}


def _once_a_minute(ip: str) -> bool:
    """True if this IP may seed now. Unlike the write limiter, loopback is not exempt: one click, one minute."""
    now = time.monotonic()
    with _lock:
        for key in [k for k, t in _last.items() if now - t > 60]:
            del _last[key]
        if ip in _last:
            return False
        _last[ip] = now
        return True


def _real_rows_today() -> int:
    start, end = events.day_bounds(events.today(), events.today())
    return db.query("SELECT COUNT(*) AS n FROM rows WHERE source != 'seed' AND created_at >= ? AND created_at < ?",
                    (start, end))[0]["n"]


@router.post("/api/demo/seed")
def seed_day(request: Request, _: str = Depends(require_role("owner"))):
    if refusal := limits.write_refusal(request):
        return refusal
    if legacy_station(request, config.STATION["id"]) is None:  # sample data belongs to the demo factory only
        return JSONResponse(status_code=404, content={"error": "not_demo", "message": "Sample shifts are only for the demo."})
    has_records = JSONResponse(status_code=409, content={
        "error": "has_records", "message": "Today already has records, so nothing was added. Carry on to step 2."})
    # The records check comes first so a second judge on a shared IP gets the friendly answer, not "wait a minute".
    if _real_rows_today() >= demo_day.MIN_REAL_ROWS:
        return has_records
    if not _once_a_minute(limits.client_ip(request)):
        return JSONResponse(status_code=429, content={"error": "busy", "message": "A sample shift was just requested. Wait a minute."})
    rows, downtime = demo_day.rows(), demo_day.downtime()
    with _seed_lock:  # One seeder at a time, so two IPs cannot both pass the check and double the day.
        if _real_rows_today() >= demo_day.MIN_REAL_ROWS:
            return has_records
        if db.MAX_ROWS - db.query("SELECT COUNT(*) AS n FROM rows")[0]["n"] < len(rows)                 or db.MAX_ROWS - db.query("SELECT COUNT(*) AS n FROM downtime")[0]["n"] < len(downtime):
            return JSONResponse(status_code=429, content={"error": "full", "message": "The demo log is full"})
        added_rows = added_downtime = 0
        try:
            for station_id, fields in rows:
                db.add_row(config.get_station(station_id), fields)
                added_rows += 1
            for _, fields in downtime:
                db.add_downtime(DowntimeIn(**fields))
                added_downtime += 1
        except Exception:
            return JSONResponse(status_code=500, content={
                "error": "partial_seed", "message": f"The sample shift stopped part way ({added_rows} batches and {added_downtime} stoppages were added)."})
    return JSONResponse(status_code=201, content={"added_rows": len(rows), "added_downtime": len(downtime),
                                                  "message": "Added a sample shift: 11 batches and 5 stoppages."})
