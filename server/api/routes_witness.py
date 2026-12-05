"""HTTP adapter for independent dial photos; provider details never reach the browser."""
import math
import re
import time

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from .. import config
from ..agents import witness
from ..store import witness_store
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
               spoken_c: float | None = Form(None)):
    received_at = time.time()
    station = config.get_station(station_id)
    if station is None or (spoken_c is not None and not math.isfinite(spoken_c)):
        return _error(422, "invalid_witness", "Unknown station or invalid temperature")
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
        result = witness.read_dial(image, mime, dial_hint=station.get("dial_hint", ""))
    except witness.NotConfigured:
        return _error(503, "gemini_not_configured", "Vertex AI is not configured")
    except witness.DialTimeout:
        return _error(504, "vision_timeout", "Dial check timed out; take the photo again")
    except Exception:
        return _error(502, "vision_failed", "Could not read the dial; try another photo")
    finally:
        limits.vision.release(ip)
    result = result.model_copy(update={"status": witness.compare(spoken_c, result)})
    stored = witness_store.save(station_id, image, extension, result, received_at)
    return {**result.model_dump(), "photo_url": stored["photo_url"], "witness_id": stored["witness_id"]}


@router.get("/photos/{filename}", include_in_schema=False)
def photo(filename: str):
    if not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", filename):
        return _error(404, "photo_not_found", "Photo not found")
    path = config.data_dir() / "photos" / filename
    if not path.is_file():
        return _error(404, "photo_not_found", "Photo not found")
    return FileResponse(path, headers={"X-Content-Type-Options": "nosniff"})
