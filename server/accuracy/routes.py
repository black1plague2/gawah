"""HTTP API routes for the accuracy loop, scoped per factory."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .. import config
from ..auth import require_role, reviewer_name
from ..registers import store as register_store
from ..tenancy import current_factory_id, current_user_id
from . import consent, dial, log as accuracy_log, metrics, phrases

router = APIRouter()
MAX_REF_BYTES = 5 * 1024 * 1024


def _error(status: int, error: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error, "message": message})


def _image_type(data: bytes) -> tuple[str | None, str | None]:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None, None


class ConsentIn(BaseModel):
    enabled: bool
    retention_days: int = Field(default=30, ge=1, le=365)
    agreed_by: str = Field(default="", max_length=80)


class PhraseActionIn(BaseModel):
    reviewer: str = Field(default="", max_length=80)


class DialKnowledgeIn(BaseModel):
    gauge_min: Optional[float] = None
    gauge_max: Optional[float] = None
    unit: str = Field(default="", max_length=20)
    reference_reading: Optional[int] = None
    notes: str = Field(default="", max_length=400)


class EntryReviewIn(BaseModel):
    decision: Literal["accept_spoken", "accept_dial", "reject"]
    reviewer: str = Field(default="", max_length=60)
    field_key: Optional[str] = None


# ---- Dashboard & logs ----

@router.get("/api/accuracy/dashboard", dependencies=[Depends(require_role("supervisor", "owner"))])
def get_dashboard(request: Request):
    return metrics.dashboard_summary(current_factory_id(request))


@router.get("/api/accuracy/logs", dependencies=[Depends(require_role("supervisor", "owner"))])
def list_logs(request: Request, register: Optional[str] = None, limit: int = Query(100, ge=1, le=500)):
    return {"logs": accuracy_log.list_logs(current_factory_id(request), register_id=register, limit=limit)}


# ---- Consent & audio retention (owner only) ----

@router.get("/api/accuracy/consent", dependencies=[Depends(require_role("owner"))])
def get_consent(request: Request):
    return consent.get_consent(current_factory_id(request))


@router.post("/api/accuracy/consent", dependencies=[Depends(require_role("owner"))])
def update_consent(data: ConsentIn, request: Request):
    factory_id = current_factory_id(request)
    person = (data.agreed_by or current_user_id(request) or "").strip()
    try:
        return consent.set_consent(
            factory_id,
            enabled=data.enabled,
            retention_days=data.retention_days,
            agreed_by=person,
        )
    except ValueError as exc:
        return _error(422, "invalid_consent", str(exc))


@router.post("/api/accuracy/audio/purge", dependencies=[Depends(require_role("owner"))])
def purge_audio(request: Request):
    count = consent.purge_expired(factory_id=current_factory_id(request))
    return {"purged": count}


# ---- Learned phrases ----

@router.get("/api/accuracy/phrases", dependencies=[Depends(require_role("supervisor", "owner"))])
def list_phrases(request: Request, status: Optional[str] = None, register: Optional[str] = None):
    return {
        "phrases": phrases.list_phrases(
            current_factory_id(request), status=status, register_id=register
        )
    }


@router.post("/api/accuracy/phrases/{phrase_id}/approve", dependencies=[Depends(require_role("supervisor", "owner"))])
def approve_phrase(phrase_id: int, request: Request, data: Optional[PhraseActionIn] = None):
    factory_id = current_factory_id(request)
    reviewer = reviewer_name(request, (data.reviewer if data else "") or current_user_id(request) or "supervisor")
    try:
        return phrases.approve_phrase(factory_id, phrase_id, approved_by=reviewer)
    except phrases.PhraseError as exc:
        return _error(exc.status_code, "phrase_error", str(exc))


@router.post("/api/accuracy/phrases/{phrase_id}/reject", dependencies=[Depends(require_role("supervisor", "owner"))])
def reject_phrase(phrase_id: int, request: Request, data: Optional[PhraseActionIn] = None):
    factory_id = current_factory_id(request)
    reviewer = reviewer_name(request, (data.reviewer if data else "") or current_user_id(request) or "supervisor")
    try:
        return phrases.reject_phrase(factory_id, phrase_id, rejected_by=reviewer)
    except phrases.PhraseError as exc:
        return _error(exc.status_code, "phrase_error", str(exc))


# ---- Dial knowledge & entry review ----

def _validate_dial_field(factory_id: str, register_id: str, field_key: str) -> str | None:
    tpl = register_store.get_register(factory_id, register_id)
    if tpl is None:
        return f"Unknown register: {register_id}"
    field = tpl.field(field_key)
    if field is None or field.witness != "dial":
        return f"Field {field_key} on {register_id} does not have witness: dial"
    return None


@router.get("/api/accuracy/dial", dependencies=[Depends(require_role("supervisor", "owner"))])
def get_dial_overview(request: Request):
    factory_id = current_factory_id(request)
    return {
        "summary": dial.dial_summary(factory_id),
        "knowledge": dial.list_knowledge(factory_id),
        "examples": dial.list_dial_examples(factory_id),
    }


@router.put("/api/accuracy/dial/{register_id}/{field_key}", dependencies=[Depends(require_role("supervisor", "owner"))])
def save_dial_knowledge(register_id: str, field_key: str, data: DialKnowledgeIn, request: Request):
    factory_id = current_factory_id(request)
    if err := _validate_dial_field(factory_id, register_id, field_key):
        return _error(422, "invalid_dial_field", err)
    try:
        return dial.upsert_knowledge(
            factory_id,
            register_id,
            field_key,
            gauge_min=data.gauge_min,
            gauge_max=data.gauge_max,
            unit=data.unit,
            reference_reading=data.reference_reading,
            notes=data.notes,
        )
    except ValueError as exc:
        return _error(422, "invalid_dial_knowledge", str(exc))


@router.post("/api/accuracy/dial/{register_id}/{field_key}/reference", dependencies=[Depends(require_role("supervisor", "owner"))])
def upload_dial_reference(
    register_id: str,
    field_key: str,
    request: Request,
    file: UploadFile = File(...),
    reading: int = Form(...),
    gauge_min: Optional[float] = Form(None),
    gauge_max: Optional[float] = Form(None),
    unit: Optional[str] = Form(None),
):
    factory_id = current_factory_id(request)
    if err := _validate_dial_field(factory_id, register_id, field_key):
        return _error(422, "invalid_dial_field", err)
    image = file.file.read(MAX_REF_BYTES + 1)
    if len(image) > MAX_REF_BYTES:
        return _error(413, "photo_too_large", "Reference dial photo must be at most 5 MB")
    mime, ext = _image_type(image)
    if mime is None or (file.content_type and mime != file.content_type):
        return _error(415, "unsupported_photo", "Use a JPEG, PNG or WebP dial photo")
    return dial.save_reference_photo(
        factory_id,
        register_id,
        field_key,
        image,
        mime,
        ext,
        reading,
        gauge_min=gauge_min,
        gauge_max=gauge_max,
        unit=unit,
    )


@router.get("/api/accuracy/dial/reference/{register_id}/{field_key}", include_in_schema=False, dependencies=[Depends(require_role("supervisor", "owner"))])
def get_dial_reference_photo(register_id: str, field_key: str, request: Request):
    factory_id = current_factory_id(request)
    dk = dial.get_knowledge(factory_id, register_id, field_key)
    if not dk or not dk.get("reference_photo_path"):
        return _error(404, "photo_not_found", "Reference photo not found")
    base = config.data_dir().resolve()
    path = (base / dk["reference_photo_path"]).resolve()
    if base not in path.parents or not path.is_file():
        return _error(404, "photo_not_found", "Reference photo not found")
    return FileResponse(path, media_type=dk.get("reference_mime"), headers={"X-Content-Type-Options": "nosniff"})


@router.post("/api/accuracy/entries/{entry_id}/review", dependencies=[Depends(require_role("supervisor", "owner"))])
def review_entry(entry_id: int, data: EntryReviewIn, request: Request):
    factory_id = current_factory_id(request)
    try:
        return dial.resolve_entry_review(
            factory_id,
            entry_id,
            decision=data.decision,
            reviewer=reviewer_name(request, data.reviewer),
            field_key=data.field_key,
        )
    except dial.EntryReviewError as exc:
        return _error(exc.status_code, "invalid_review", str(exc))
