"""Worker app: the /s/{station_id} QR landing page, today's count, the audio prompt list, and the page's own files.

The page itself is public HTML like the other pages (the data calls it makes are what the roles protect), but it
never shows anything about a station that is not in the caller's own factory: a station of another factory gets the
same friendly "not found" page as one that does not exist.
"""
import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .. import config
from ..auth import require_role, settings as auth_settings
from ..registers import store as register_store
from ..store import db, events
from ..tenancy import current_factory_id

router = APIRouter()

STATION_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
PROMPT_KEYS = ("boliye", "phir_se_boliye", "save_ho_gaya", "abhi_nahi_bheja", "photo_lijiye")
NO_STORE = {"Cache-Control": "no-store"}


def _page(name: str, status_code: int = 200) -> FileResponse:
    return FileResponse(config.WEB_DIR / "worker" / name, status_code=status_code, headers=NO_STORE)


@router.get("/s/{station_id}", include_in_schema=False)
def station_page(station_id: str, request: Request):
    """What a machine sticker opens. Signed-in people get the worker screen. Nobody signed in (or a shared phone nobody
    has put a PIN into) goes to the name-and-PIN picker first and comes back here. A station that is not in the
    caller's factory is a friendly 404 page, whatever the reason."""
    if not STATION_ID_RE.fullmatch(station_id):
        return _page("not-found.html", 404)
    role = getattr(request.state, "role", "anonymous" if auth_settings.auth_required() else "demo")
    sign_in = RedirectResponse(f"/worker?next={quote(f'/s/{station_id}', safe='')}", status_code=302, headers=NO_STORE)
    if role == "anonymous":
        return sign_in  # no factory is known yet, so nothing about this station is checked or revealed
    if register_store.get_station(current_factory_id(request), station_id) is None:
        return _page("not-found.html", 404)
    return sign_in if role == "device" else _page("index.html")


@router.get("/api/worker/today")
def station_today_count(
    request: Request,
    station: str = Query(..., min_length=1, max_length=64),
    _: str = Depends(require_role("worker", "supervisor", "owner")),
):
    """Records completed today (India time) at this station: register entries, plus legacy rows for the old stations."""
    factory_id = current_factory_id(request)
    st = register_store.get_station(factory_id, station)
    if st is None:
        return JSONResponse(status_code=404, content={"error": "unknown_station", "message": station})
    day = events.today()
    start, end = events.day_bounds(day, day)
    count = db.query(
        "SELECT COUNT(*) AS n FROM entries WHERE factory_id = ? AND station_id = ? AND created_at >= ? AND created_at < ?",
        (factory_id, station, start, end),
    )[0]["n"]
    if st.get("legacy"):
        count += db.query(
            "SELECT COUNT(*) AS n FROM rows WHERE factory_id = ? AND station_id = ? AND created_at >= ? AND created_at < ?",
            (factory_id, station, start, end),
        )[0]["n"]
    return {"station_id": station, "date": day.isoformat(), "count": int(count)}


@router.get("/api/worker/prompts")
def available_prompts(_: str = Depends(require_role("worker", "supervisor", "owner"))):
    """Which spoken prompts exist on disk. The page plays only these, so a missing file never causes an error."""
    audio_dir = config.WEB_DIR / "worker" / "audio"
    return {"available": [key for key in PROMPT_KEYS if (audio_dir / f"{key}.wav").is_file()]}


@router.get("/vendor/jsqr.js", include_in_schema=False)
def vendored_jsqr():
    return FileResponse(config.WEB_DIR / "vendor" / "jsQR.js", media_type="text/javascript")


def install(app) -> None:
    """One call from server/main.py."""
    app.include_router(router)
    app.mount("/worker-ui", StaticFiles(directory=config.WEB_DIR / "worker"), name="worker-ui")
