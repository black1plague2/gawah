"""Server-owned photo observations, persisted by opaque ID without changing the DB schema."""
from hashlib import sha256
import json
import re
import time
from uuid import uuid4

from .. import config
from ..domain.contracts import WitnessResult

UNCLAIMED_TTL_SECONDS = 30 * 60
MAX_UNCLAIMED = 200  # The demo's data dir is memory-backed, so unclaimed photos must not pile up.


def save(station_id: str, image: bytes, extension: str, result: WitnessResult,
         received_at: float | None = None) -> dict:
    """received_at is when the upload request arrived, before the slow vision check."""
    witness_id = uuid4().hex
    root = config.data_dir()
    photos, records = root / "photos", root / "witness"
    photos.mkdir(exist_ok=True)
    records.mkdir(exist_ok=True)
    photo = photos / f"{witness_id}.{extension}"
    record = {"station_id": station_id, "result": result.model_dump(),
              "photo_url": f"/photos/{photo.name}", "photo_sha256": sha256(image).hexdigest(),
              "received_at": time.time() if received_at is None else received_at}
    try:
        photo.write_bytes(image)
        (records / f"{witness_id}.json").write_text(json.dumps(record), encoding="utf-8")
    except OSError:
        photo.unlink(missing_ok=True)
        (records / f"{witness_id}.json").unlink(missing_ok=True)
        raise
    _cleanup(records, photos)
    return {"witness_id": witness_id, **record}


def _cleanup(records, photos) -> None:
    """Drop unclaimed photos past the TTL or beyond the newest MAX_UNCLAIMED.

    A photo with a .used marker was claimed by a saved row (its photo_url and sha256 are
    shown and sealed), so it is never touched. Cleanup must never fail a save.
    """
    try:
        now = time.time()
        unclaimed = []
        for path in records.glob("*.json"):
            if path.with_suffix(".used").exists():
                continue
            unclaimed.append((path.stat().st_mtime, path))
        unclaimed.sort(key=lambda item: item[0], reverse=True)
        for rank, (mtime, path) in enumerate(unclaimed):
            if rank >= MAX_UNCLAIMED or now - mtime > UNCLAIMED_TTL_SECONDS:
                for photo in photos.glob(f"{path.stem}.*"):
                    photo.unlink(missing_ok=True)
                path.unlink(missing_ok=True)
    except OSError:
        pass


def resolve(witness_id: str, station_id: str, spoken_c) -> dict:
    """Attach only a server-held observation; compare again against the saved draft."""
    from ..agents.witness import compare

    if not re.fullmatch(r"[0-9a-f]{32}", witness_id):
        raise ValueError("Unknown witness ID")
    if _marker(witness_id).exists():
        raise ValueError("Unknown or invalid witness ID")
    try:
        record = json.loads((config.data_dir() / "witness" / f"{witness_id}.json").read_text(encoding="utf-8"))
        if record["station_id"] != station_id:
            raise ValueError("Witness belongs to another station")
        result = WitnessResult.model_validate(record["result"])
        photo_url = record["photo_url"]
        if not re.fullmatch(rf"/photos/{witness_id}\.(jpg|png|webp)", photo_url):
            raise ValueError("Invalid witness photo")
        image = (config.data_dir() / "photos" / photo_url.rsplit("/", 1)[1]).read_bytes()
        if sha256(image).hexdigest() != record["photo_sha256"]:
            raise ValueError("Witness photo changed")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("Unknown or invalid witness ID") from exc
    return {"witness": result.model_copy(update={"status": compare(spoken_c, result)}),
            "photo_url": photo_url, "photo_sha256": record["photo_sha256"]}


def received_at(witness_id: str) -> float | None:
    """When the upload request was received; None if unknown (treated as stale)."""
    try:
        record = json.loads((config.data_dir() / "witness" / f"{witness_id}.json").read_text(encoding="utf-8"))
        return float(record["received_at"])
    except (OSError, KeyError, TypeError, ValueError):
        return None


def _marker(witness_id: str):
    return config.data_dir() / "witness" / f"{witness_id}.used"


def consume(witness_id: str) -> None:
    """Atomically mark a photo used; a second caller gets the unknown-ID error."""
    try:
        with open(_marker(witness_id), "x"):
            pass
    except FileExistsError as exc:
        raise ValueError("Unknown or invalid witness ID") from exc


def release(witness_id: str) -> None:
    """Return a consumed photo when the record insert failed, so it can be retried."""
    _marker(witness_id).unlink(missing_ok=True)


def claim(witness_id: str, station_id: str, spoken_c) -> dict:
    """Resolve then consume in one step; callers release() if the record insert fails."""
    attached = resolve(witness_id, station_id, spoken_c)
    consume(witness_id)
    return attached
