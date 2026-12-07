"""HTTP routes and static mounts for Gawah Studio, the Setup Wizard, and QR sticker sheets."""
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, ValidationError

from .. import config
from ..api import limits
from ..auth import page_guard, require_role
from ..registers import store
from ..registers.template import first_error
from ..store import accounts
from ..tenancy import current_factory_id
from . import templates

router = APIRouter()


class FromTemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template_id: str
    register_id: Optional[str] = None
    name_en: Optional[str] = None
    name_hi: Optional[str] = None


class FactoryNameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str


def _error(status: int, error: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error, "message": message})


def _public_factory(factory: dict) -> dict:
    return {"id": factory["id"], "name": factory["name"], "demo": bool(factory["demo"])}


# ---- templates & draft registers -------------------------------------------------------------------------------

@router.get("/api/templates")
def list_templates(_: str = Depends(require_role("worker", "supervisor", "owner"))):
    return {"templates": [t.model_dump(mode="json") | templates.category_of(t.id) for t in templates.list_templates()]}


@router.post("/api/registers/from-template", status_code=201)
def create_from_template(
    data: FromTemplateIn,
    request: Request,
    _: str = Depends(require_role("owner")),
):
    if refusal := limits.write_refusal(request):
        return refusal
    try:
        saved = templates.create_from_template(
            current_factory_id(request),
            data.template_id.strip(),
            register_id=data.register_id,
            name_en=data.name_en,
            name_hi=data.name_hi,
        )
    except KeyError:
        return _error(404, "unknown_template", f"Unknown template: {data.template_id}")
    except ValidationError as exc:
        return _error(422, "invalid_register", first_error(exc))
    except (ValueError, store.RegisterError) as exc:
        return _error(422, "invalid_register", str(exc))
    return saved.model_dump(mode="json")


# ---- factory name (for setup wizard step 1) -------------------------------------------------------------------

@router.get("/api/studio/factory")
def get_factory(request: Request, _: str = Depends(require_role("owner"))):
    factory = accounts.get_factory(current_factory_id(request))
    if factory is None:
        return _error(404, "unknown_factory", "Factory not found")
    return _public_factory(factory)


def _update_factory(data: FactoryNameIn, request: Request, role: str):
    if refusal := limits.write_refusal(request):
        return refusal
    factory_id = current_factory_id(request)
    factory = accounts.get_factory(factory_id)
    if factory is None:
        return _error(404, "unknown_factory", "Factory not found")
    if role == "demo" or factory.get("demo"):
        return _error(403, "forbidden", "Demo factory name cannot be changed")
    clean = data.name.strip()
    if not 1 <= len(clean) <= 80:
        return _error(422, "invalid_factory", "Factory name must be 1 to 80 characters")
    with accounts.connect() as conn:
        conn.run("UPDATE factories SET name = ? WHERE id = ?", (clean, factory_id))
        updated = conn.one("SELECT * FROM factories WHERE id = ?", (factory_id,))
    return _public_factory(updated)


@router.put("/api/studio/factory")
def put_factory(data: FactoryNameIn, request: Request, role: str = Depends(require_role("owner"))):
    return _update_factory(data, request, role)


@router.patch("/api/studio/factory")
def patch_factory(data: FactoryNameIn, request: Request, role: str = Depends(require_role("owner"))):
    return _update_factory(data, request, role)


# ---- HTML pages & vendored QR generator ------------------------------------------------------------------------

def _page(folder: str, filename: str):
    def serve(request: Request):
        if blocked := page_guard(request, "owner", "supervisor"):
            return blocked
        return FileResponse(config.WEB_DIR / folder / filename, headers={"Cache-Control": "no-store"})
    return serve


router.add_api_route("/studio", _page("studio", "studio.html"), methods=["GET"], include_in_schema=False)
router.add_api_route("/setup", _page("setup", "setup.html"), methods=["GET"], include_in_schema=False)
router.add_api_route("/setup/qr", _page("setup", "qr.html"), methods=["GET"], include_in_schema=False)


@router.get("/vendor/qrcode.js", include_in_schema=False)
def vendor_qrcode():
    return FileResponse(config.WEB_DIR / "vendor" / "qrcode.js", media_type="text/javascript")


def install(app) -> None:
    """Install Studio, Setup Wizard, and QR Sheet routes plus static mounts."""
    app.include_router(router)
    app.mount("/studio", StaticFiles(directory=config.WEB_DIR / "studio"), name="studio")
    app.mount("/setup", StaticFiles(directory=config.WEB_DIR / "setup"), name="setup")
