"""Per-factory branding: a Hindi display name and one small logo. The owner sets them; everyone signed in to the same
factory can read them (the QR sticker sheet and the worker screen show them).

Files live in <data dir>/branding/<factory id>/ : brand.json (the source of truth) and logo.<png|jpg|webp>. The logo is
served only to people signed in to that same factory, like /photos. The folder is part of the cloud backup."""
import json
import re
import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, JSONResponse

from .. import config
from ..auth import require_role
from ..tenancy import current_factory_id
from . import limits

router = APIRouter()
MAX_LOGO_BYTES = 200 * 1024
MAX_NAME_CHARS = 80
FACTORY_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
LOGO_NAME = re.compile(r"^logo\.(png|jpg|webp)$")
MIME_BY_EXT = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


def _error(code, name, message):
    return JSONResponse(status_code=code, content={"error": name, "message": message})


def _image_type(data: bytes):
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None, None


def folder(factory_id: str):
    return config.data_dir() / "branding" / factory_id


def read_brand(factory_id: str) -> dict:
    """{"name_hi": str, "logo": "logo.png" | None, "v": int}; empty values when nothing was saved."""
    empty = {"name_hi": "", "logo": None, "v": 0}
    if not FACTORY_ID.match(factory_id):
        return empty
    try:
        data = json.loads((folder(factory_id) / "brand.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty
    logo = data.get("logo")
    if not (isinstance(logo, str) and LOGO_NAME.match(logo) and (folder(factory_id) / logo).is_file()):
        logo = None
    name = data.get("name_hi")
    return {"name_hi": name if isinstance(name, str) else "", "logo": logo, "v": int(data.get("v") or 0)}


def _write_brand(factory_id: str, brand: dict) -> None:
    root = folder(factory_id)
    root.mkdir(parents=True, exist_ok=True)
    brand = {**brand, "v": int(time.time() * 1000)}
    tmp = root / "brand.json.tmp"
    tmp.write_text(json.dumps(brand, ensure_ascii=False), encoding="utf-8")
    tmp.replace(root / "brand.json")


def _view(factory_id: str) -> dict:
    brand = read_brand(factory_id)
    url = f"/branding/{factory_id}/logo?v={brand['v']}" if brand["logo"] else None
    return {"name_hi": brand["name_hi"], "logo_url": url}


@router.get("/api/branding")
def get_branding(request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    return _view(current_factory_id(request))


@router.put("/api/branding")
async def set_branding(request: Request, _: str = Depends(require_role("owner"))):
    if refusal := limits.write_refusal(request):
        return refusal
    try:
        body = await request.json()
    except ValueError:
        body = None
    name = body.get("name_hi") if isinstance(body, dict) else None
    if not isinstance(name, str):
        return _error(422, "invalid_name", "Send the factory name in Hindi as text")
    name = " ".join(name.split())
    if len(name) > MAX_NAME_CHARS:
        return _error(422, "name_too_long", f"The name can be at most {MAX_NAME_CHARS} characters")
    factory_id = current_factory_id(request)
    if not FACTORY_ID.match(factory_id):
        return _error(422, "invalid_factory", "Unknown factory")
    _write_brand(factory_id, {**read_brand(factory_id), "name_hi": name})
    return _view(factory_id)


@router.post("/api/branding/logo")
async def upload_logo(request: Request, _: str = Depends(require_role("owner"))):
    """The image itself is the request body (Content-Type: image/png, image/jpeg or image/webp), at most 200 KB."""
    if refusal := limits.write_refusal(request):
        return refusal
    factory_id = current_factory_id(request)
    if not FACTORY_ID.match(factory_id):
        return _error(422, "invalid_factory", "Unknown factory")
    data = await request.body()
    if not data:
        return _error(422, "empty_logo", "Choose a logo image")
    if len(data) > MAX_LOGO_BYTES:
        return _error(413, "logo_too_large", "The logo must be at most 200 KB")
    mime, extension = _image_type(data)
    declared = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if mime is None or mime != declared:
        return _error(415, "unsupported_logo", "Use a PNG, JPG or WebP logo")
    root = folder(factory_id)
    root.mkdir(parents=True, exist_ok=True)
    for old in root.glob("logo.*"):
        if LOGO_NAME.match(old.name):
            old.unlink(missing_ok=True)
    (root / f"logo.{extension}").write_bytes(data)
    _write_brand(factory_id, {**read_brand(factory_id), "logo": f"logo.{extension}"})
    return _view(factory_id)


@router.delete("/api/branding/logo")
def delete_logo(request: Request, _: str = Depends(require_role("owner"))):
    if refusal := limits.write_refusal(request):
        return refusal
    factory_id = current_factory_id(request)
    if FACTORY_ID.match(factory_id):
        root = folder(factory_id)
        for old in root.glob("logo.*") if root.is_dir() else []:
            if LOGO_NAME.match(old.name):
                old.unlink(missing_ok=True)
        if root.is_dir():
            _write_brand(factory_id, {**read_brand(factory_id), "logo": None})
    return _view(factory_id)


@router.get("/branding/{factory_id}/logo", include_in_schema=False)
def logo(factory_id: str, request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    """Only the signed-in person's own factory; any other id answers "not found", never "forbidden"."""
    if not FACTORY_ID.match(factory_id) or factory_id != current_factory_id(request):
        return _error(404, "logo_not_found", "No logo")
    brand = read_brand(factory_id)
    if not brand["logo"]:
        return _error(404, "logo_not_found", "No logo")
    extension = brand["logo"].rsplit(".", 1)[1]
    return FileResponse(folder(factory_id) / brand["logo"], media_type=MIME_BY_EXT[extension],
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-cache"})
