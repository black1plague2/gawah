"""Owner dashboard HTTP routes (/owner, /owner-ui/*, /api/owner/summary, /api/owner/daily-summary)."""
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import config
from ..agents import analyst
from ..api import limits
from ..auth import page_guard, require_role
from ..tenancy import current_factory_id
from . import summary

router = APIRouter()


class DailySummaryRequest(BaseModel):
    lang: Literal["en", "hi"] = "en"


@router.get("/owner", include_in_schema=False)
def owner_page(request: Request):
    if blocked := page_guard(request, "owner", "supervisor"):
        return blocked
    return FileResponse(Path(config.WEB_DIR) / "owner" / "owner.html")


@router.get("/api/owner/summary", dependencies=[Depends(require_role("supervisor", "owner"))])
def get_owner_summary(request: Request):
    return summary.build_summary(current_factory_id(request))


@router.post("/api/owner/daily-summary", dependencies=[Depends(require_role("supervisor", "owner"))])
async def post_daily_summary(body: DailySummaryRequest, request: Request):
    if refusal := limits.analyst_refusal(request):
        return refusal
    try:
        return await summary.generate_daily_summary(current_factory_id(request), body.lang)
    except analyst.Unavailable as exc:
        return JSONResponse(status_code=503, content={"error": "analyst_unavailable", "message": str(exc)})


def install(app) -> None:
    app.include_router(router)
    app.mount("/owner-ui", StaticFiles(directory=Path(config.WEB_DIR) / "owner"), name="owner-ui")
