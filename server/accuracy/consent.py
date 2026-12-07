"""Audio recording consent switch and scheduled retention purge (per factory, off by default)."""
import io
import re
import wave
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from .. import config
from ..store import db
from ..tenancy import DEFAULT_FACTORY

DEFAULT_RETENTION_DAYS = 30
MAX_RETENTION_DAYS = 365
MAX_AUDIO_BYTES = 10 * 1024 * 1024

MIME_TO_EXT = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/aac": "aac",
    "audio/mpeg": "mp3",
    "audio/pcm": "pcm",
}


def _safe_factory_dir(factory_id: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "_", factory_id or DEFAULT_FACTORY).strip("_")
    return cleaned or DEFAULT_FACTORY


def audio_root(factory_id: str) -> Path:
    root = (config.data_dir() / "accuracy_audio" / _safe_factory_dir(factory_id)).resolve()
    base = (config.data_dir() / "accuracy_audio").resolve()
    if root != base and base not in root.parents:
        raise ValueError("Invalid factory audio path")
    return root


def get_consent(factory_id: str) -> dict[str, Any]:
    rows = db.query("SELECT * FROM accuracy_consent WHERE factory_id = ?", (factory_id,))
    if not rows:
        return {
            "factory_id": factory_id,
            "enabled": False,
            "retention_days": DEFAULT_RETENTION_DAYS,
            "agreed_by": "",
            "agreed_at": None,
            "updated_at": None,
        }
    row = rows[0]
    return {
        "factory_id": row["factory_id"],
        "enabled": bool(row["enabled"]),
        "retention_days": int(row["retention_days"]),
        "agreed_by": row["agreed_by"],
        "agreed_at": row["agreed_at"],
        "updated_at": row["updated_at"],
    }


def is_enabled(factory_id: str) -> bool:
    return get_consent(factory_id)["enabled"]


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _unlink_paths(file_paths: list[str]) -> None:
    data_base = config.data_dir().resolve()
    for rel in file_paths:
        candidate = (data_base / rel).resolve()
        if data_base in candidate.parents:
            candidate.unlink(missing_ok=True)


def set_consent(
    factory_id: str,
    *,
    enabled: bool,
    retention_days: int = DEFAULT_RETENTION_DAYS,
    agreed_by: str = "",
) -> dict[str, Any]:
    days = int(retention_days)
    if not 1 <= days <= MAX_RETENTION_DAYS:
        raise ValueError(f"retention_days must be between 1 and {MAX_RETENTION_DAYS}")
    person = (agreed_by or "").strip()[:80]
    if enabled and not person:
        raise ValueError("agreed_by is required to enable audio recording consent")
    now_iso = db.iso(db.now())
    paths_to_delete: list[str] = []

    def work(tx):
        existing = tx.execute("SELECT * FROM accuracy_consent WHERE factory_id = ?", (factory_id,))
        if existing:
            prev = existing[0]
            agreed_at = now_iso if enabled else prev["agreed_at"]
            final_person = person or prev["agreed_by"]
            tx.execute(
                "UPDATE accuracy_consent SET enabled = ?, retention_days = ?, agreed_by = ?, "
                "agreed_at = ?, updated_at = ? WHERE factory_id = ?",
                (1 if enabled else 0, days, final_person, agreed_at, now_iso, factory_id),
            )
        else:
            agreed_at = now_iso if enabled else None
            tx.execute(
                "INSERT INTO accuracy_consent (factory_id, enabled, retention_days, agreed_by, agreed_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (factory_id, 1 if enabled else 0, days, person, agreed_at, now_iso),
            )
        if not enabled:
            clips = tx.execute("SELECT file_path FROM accuracy_audio WHERE factory_id = ?", (factory_id,))
            if clips:
                paths_to_delete.extend(c["file_path"] for c in clips)
                tx.execute("DELETE FROM accuracy_audio WHERE factory_id = ?", (factory_id,))
                tx.execute(
                    "UPDATE correction_logs SET audio_path = NULL WHERE factory_id = ? AND audio_path IS NOT NULL",
                    (factory_id,),
                )
        else:
            clips = tx.execute(
                "SELECT id, created_at, expires_at FROM accuracy_audio WHERE factory_id = ?",
                (factory_id,),
            )
            for clip in clips:
                created_dt = _parse_iso(clip["created_at"])
                existing_exp_dt = _parse_iso(clip["expires_at"])
                new_exp_dt = min(existing_exp_dt, created_dt + timedelta(days=days))
                if new_exp_dt < existing_exp_dt:
                    tx.execute(
                        "UPDATE accuracy_audio SET expires_at = ? WHERE id = ? AND factory_id = ?",
                        (db.iso(new_exp_dt), clip["id"], factory_id),
                    )

    db.transaction(work)
    if paths_to_delete:
        _unlink_paths(paths_to_delete)
    return get_consent(factory_id)


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw 16-bit mono PCM bytes into a standard WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def save_audio(
    factory_id: str,
    audio_bytes: bytes,
    *,
    mime_type: str = "audio/wav",
    station_id: str = "",
    register_id: str = "",
    transcript: str = "",
    log_id: int | None = None,
    entry_id: int | None = None,
    row_id: int | None = None,
) -> dict[str, Any] | None:
    """Store an audio clip ONLY when the factory's consent switch is enabled."""
    consent = get_consent(factory_id)
    if not consent["enabled"]:
        return None
    if not audio_bytes or len(audio_bytes) > MAX_AUDIO_BYTES:
        return None
    ext = MIME_TO_EXT.get((mime_type or "").split(";")[0].strip().lower())
    if ext is None:
        raise ValueError(f"Unsupported audio type: {mime_type}")

    directory = audio_root(factory_id)
    directory.mkdir(parents=True, exist_ok=True)
    clip_name = f"{uuid4().hex}.{ext}"
    target = (directory / clip_name).resolve()
    target.write_bytes(audio_bytes)

    now = db.now()
    created_at = db.iso(now)
    expires_at = db.iso(now + timedelta(days=int(consent["retention_days"])))
    rel_path = f"accuracy_audio/{_safe_factory_dir(factory_id)}/{clip_name}"

    def work(tx):
        saved = tx.execute(
            "INSERT INTO accuracy_audio "
            "(factory_id, log_id, entry_id, row_id, station_id, register_id, transcript, "
            "file_path, mime_type, expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING *",
            (
                factory_id,
                log_id,
                entry_id,
                row_id,
                station_id,
                register_id,
                (transcript or "")[:1000],
                rel_path,
                mime_type,
                expires_at,
                created_at,
            ),
        )[0]
        if log_id is not None:
            tx.execute(
                "UPDATE correction_logs SET audio_path = ? WHERE id = ? AND factory_id = ?",
                (rel_path, log_id, factory_id),
            )
        return saved

    try:
        return dict(db.transaction(work))
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def list_audio(factory_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
    rows = db.query(
        "SELECT * FROM accuracy_audio WHERE factory_id = ? ORDER BY id DESC LIMIT ?",
        (factory_id, limit),
    )
    return [dict(r) for r in rows]


def purge_expired(now: datetime | None = None, factory_id: str | None = None) -> int:
    """Delete expired audio files from disk and DB according to each factory's retention window."""
    cutoff = db.iso(now or db.now())
    if factory_id is not None:
        expired = db.query(
            "SELECT id, factory_id, log_id, file_path FROM accuracy_audio WHERE factory_id = ? AND expires_at <= ?",
            (factory_id, cutoff),
        )
    else:
        expired = db.query(
            "SELECT id, factory_id, log_id, file_path FROM accuracy_audio WHERE expires_at <= ?",
            (cutoff,),
        )
    if not expired:
        return 0

    _unlink_paths([clip["file_path"] for clip in expired])

    ids = [clip["id"] for clip in expired]
    paths = [clip["file_path"] for clip in expired]

    def work(tx):
        placeholders = ", ".join("?" * len(ids))
        tx.execute(f"DELETE FROM accuracy_audio WHERE id IN ({placeholders})", tuple(ids))
        path_placeholders = ", ".join("?" * len(paths))
        tx.execute(
            f"UPDATE correction_logs SET audio_path = NULL WHERE audio_path IN ({path_placeholders})",
            tuple(paths),
        )

    db.transaction(work)
    return len(expired)
