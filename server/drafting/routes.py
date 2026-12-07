"""POST /api/registers/draft-from-photo: owner uploads a photo of a paper register, gets a DRAFT back. Saves nothing."""
from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import JSONResponse

from .. import config
from ..api import limits
from ..api.routes_witness import MAX_BYTES, _image_type
from ..auth import require_role
from ..tenancy import current_factory_id
from . import photo_register

router = APIRouter()


def _error(code, name, message, notes=None):
    body = {"error": name, "message": message}
    if notes is not None:
        body["notes"] = notes
    return JSONResponse(status_code=code, content=body)


@router.post("/api/registers/draft-from-photo")
def draft_from_photo(request: Request, file: UploadFile = File(...), _: str = Depends(require_role("owner"))):
    current_factory_id(request)  # the draft is for this factory's owner; usage is metered against it
    if refusal := limits.write_refusal(request):
        return refusal
    image = file.file.read(MAX_BYTES + 1)
    if len(image) > MAX_BYTES:
        return _error(413, "photo_too_large", "Photo must be at most 5 MB")
    mime, _ext = _image_type(image)
    if mime is None or mime != file.content_type:
        return _error(415, "unsupported_photo", "Use a JPEG, PNG or WebP photo")
    if not config.live_configured():
        return _error(503, "gemini_not_configured",
                      "AI is not switched on for this factory yet, so a photo cannot be read. Build the register by hand or from a template.")
    ip = limits.client_ip(request)
    if not limits.vision.acquire(ip):
        return _error(429, "busy", "Too many photo checks right now; wait a moment and try again")
    try:
        template, notes = photo_register.draft_from_photo(image, mime)
    except photo_register.NotConfigured:
        return _error(503, "gemini_not_configured",
                      "AI is not switched on for this factory yet, so a photo cannot be read. Build the register by hand or from a template.")
    except photo_register.DraftTimeout:
        return _error(504, "vision_timeout", "Reading the photo took too long; try again")
    except photo_register.DraftInvalid as invalid:
        return _error(422, "unreadable_register", "Could not make a register from this photo", invalid.notes)
    except Exception:
        return _error(502, "vision_failed", "Could not read the photo; try another one")
    finally:
        limits.vision.release(ip)
    return {"template": template, "notes": notes}
