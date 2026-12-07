"""Factory pack routes (owner only): preview, apply, export, and the /setup/import page."""
import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, JSONResponse

from .. import config
from ..api import limits
from ..auth import page_guard, require_role
from ..store import accounts
from ..tenancy import current_factory_id
from . import service
from .schema import MAX_BYTES

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


def _error(status: int, error: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error, "message": message}, headers=NO_STORE)


async def _read_pack(request: Request):
    """The pack from the request body, or a refusal response."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_BYTES:
        return None, _error(413, "too_big", "This file is over 1 MB. A factory pack must be smaller. / फ़ाइल 1 MB से बड़ी है।")
    body = await request.body()
    if len(body) > MAX_BYTES:
        return None, _error(413, "too_big", "This file is over 1 MB. A factory pack must be smaller. / फ़ाइल 1 MB से बड़ी है।")
    try:
        raw = json.loads(body)
    except ValueError:
        return None, _error(422, "not_json", "This is not valid JSON. Check the file is a factory pack. / यह सही JSON नहीं है।")
    if not isinstance(raw, dict):
        return None, _error(422, "not_pack", "A factory pack is a JSON object. / फ़ैक्टरी पैक JSON object होता है।")
    return raw, None


def _report(a: service.Analysis) -> dict:
    return {"ok": a.ok, "errors": [i.as_dict() for i in a.issues], "warnings": [i.as_dict() for i in a.warnings], "plan": a.plan}


@router.post("/api/factory-pack/preview")
async def preview(request: Request, _: str = Depends(require_role("owner"))):
    if refusal := limits.write_refusal(request):
        return refusal
    raw, bad = await _read_pack(request)
    if bad:
        return bad
    return JSONResponse(_report(service.analyse(current_factory_id(request), raw)), headers=NO_STORE)


@router.post("/api/factory-pack/apply")
async def apply(request: Request, role: str = Depends(require_role("owner"))):
    if refusal := limits.write_refusal(request):
        return refusal
    factory_id = current_factory_id(request)
    if role == "demo" or (accounts.get_factory(factory_id) or {}).get("demo"):
        return _error(403, "forbidden", "A factory pack cannot be applied to the demo factory")
    raw, bad = await _read_pack(request)
    if bad:
        return bad
    a, credentials = service.apply(factory_id, raw, agreed_by=getattr(request.state, "user_name", None) or "owner")
    if not a.ok:
        return JSONResponse(_report(a), status_code=422, headers=NO_STORE)
    # `credentials` is the only place the new PINs and temporary passwords ever appear. Nothing stores or logs them.
    return JSONResponse({**_report(a), "credentials": credentials}, headers=NO_STORE)


@router.get("/api/factory-pack/export")
def export(request: Request, _: str = Depends(require_role("owner"))):
    pack = service.export_pack(current_factory_id(request))
    return JSONResponse(pack, headers={**NO_STORE, "Content-Disposition": 'attachment; filename="factory-pack.json"'})


def _page(request: Request):
    if blocked := page_guard(request, "owner"):
        return blocked
    return FileResponse(config.WEB_DIR / "setup" / "import.html", headers=NO_STORE)


router.add_api_route("/setup/import", _page, methods=["GET"], include_in_schema=False)


def install(app) -> None:
    app.include_router(router)
