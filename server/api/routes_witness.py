"""HTTP adapter for independent dial photos; provider details never reach the browser."""
import math
import re
import time

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from .. import config
from ..auth import require_role
from ..accuracy import dial as accuracy_dial
from ..agents import witness
from ..registers import builtin, store as registers
from ..store import witness_store
from ..tenancy import current_factory_id
from . import limits

router = APIRouter()
MAX_BYTES = 5 * 1024 * 1024


def _error(code, name, message):
    return JSONResponse(status_code=code, content={"error": name, "message": message})


def _image_type(data):
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None, None


@router.post("/api/witness")
def check_dial(request: Request, file: UploadFile = File(...), station_id: str = Form(...),
               spoken_c: float | None = Form(None), field: str | None = Form(None),
               _: str = Depends(require_role("worker", "supervisor", "owner"))):
    """`field` names the register field being checked (a number field with `witness: dial`); without it the dial
    is the production temperature. `spoken_c` is the number the worker said, whatever the unit."""
    received_at = time.time()
    factory_id = current_factory_id(request)
    station = registers.get_station(factory_id, station_id)
    if station is None or (spoken_c is not None and not math.isfinite(spoken_c)):
        return _error(422, "invalid_witness", "Unknown station or invalid temperature")
    dial_field = None
    register_id = builtin.PRODUCTION_ID
    if field:
        templates = [t for rid in station["register_ids"] if (t := registers.template_for_station(factory_id, station, rid))]
        match = next(((t, f) for t in templates for f in t.dial_fields() if f.key == field), None)
        if match is None:
            return _error(422, "invalid_witness", "That field has no dial photo check")
        register_id = match[0].id
        dial_field = match[1]
    field_key = dial_field.key if dial_field else "temperature_c"
    dk = accuracy_dial.get_knowledge(factory_id, register_id, field_key)
    image = file.file.read(MAX_BYTES + 1)
    if len(image) > MAX_BYTES:
        return _error(413, "photo_too_large", "Dial photo must be at most 5 MB")
    mime, extension = _image_type(image)
    if mime is None or mime != file.content_type:
        return _error(415, "unsupported_photo", "Use a JPEG, PNG or WebP dial photo")
    if not config.live_configured():
        return _error(503, "gemini_not_configured", "Vertex AI is not configured")
    ip = limits.client_ip(request)
    if not limits.vision.acquire(ip):
        return _error(429, "busy", "Too many photo checks right now; wait a moment and try again")
    try:
        hint = (dial_field.dial_hint if dial_field else "") or station.get("dial_hint", "")
        kwargs = {"dial_hint": hint}
        if dk is not None:
            kwargs["dial_knowledge"] = dk
        if dial_field:
            kwargs["field"] = dial_field
        result = witness.read_dial(image, mime, **kwargs)
    except witness.NotConfigured:
        return _error(503, "gemini_not_configured", "Vertex AI is not configured")
    except witness.DialTimeout:
        return _error(504, "vision_timeout", "Dial check timed out; take the photo again")
    except Exception:
        return _error(502, "vision_failed", "Could not read the dial; try another photo")
    finally:
        limits.vision.release(ip)
    result = result.model_copy(update={"status": witness.compare(spoken_c, result,
                                                                 **witness_store.compare_args(dial_field))})
    stored = witness_store.save(station_id, image, extension, result, received_at, factory_id)
    return {**result.model_dump(), "photo_url": stored["photo_url"], "witness_id": stored["witness_id"]}


@router.get("/photos/{filename}", include_in_schema=False)
def photo(filename: str, request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    if not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", filename):
        return _error(404, "photo_not_found", "Photo not found")
    path = config.data_dir() / "photos" / filename
    if not path.is_file():
        return _error(404, "photo_not_found", "Photo not found")
    if not witness_store.belongs_to_factory(filename, current_factory_id(request)):
        return _error(404, "photo_not_found", "Photo not found")
    return FileResponse(path, headers={"X-Content-Type-Options": "nosniff"})
