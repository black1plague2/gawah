"""AI usage and cost (GET /api/usage) and backup health (GET /api/backup/status). Owner-only once accounts land."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from .. import usage
from ..auth import require_role
from ..store import backup, events

router = APIRouter()


@router.get("/api/usage")
def get_usage(request: Request, from_date: Optional[date] = Query(None, alias="from"),
              to_date: Optional[date] = Query(None, alias="to"),
              _: str = Depends(require_role("owner"))):
    """Calls, tokens, estimated cost in rupees and cost per saved record for the signed-in factory. Default: the last 7 IST days. Costs are estimates (price_note says so); cost_per_saved_record_inr is null when there is no data yet."""
    if from_date is None and to_date is None:
        first, last = usage.default_span()
    else:  # same rule as the exports: only from means up to today, only to means that one day
        last = to_date or events.today()
        first = from_date or last
    if events.out_of_bounds(first, last) or last < first:
        return JSONResponse(status_code=422, content={"error": "invalid_range",
                                                      "message": "to is before from, or a date is outside 2000 to 2100"})
    return usage.summary(getattr(request.state, "factory_id", None) or "default", first, last)


@router.get("/api/backup/status")
def backup_status(_: str = Depends(require_role("owner"))):
    """Is the register being backed up? No bucket names or credentials."""
    return backup.status()
