"""Keep the register across restarts: online SQLite backups to a Google Cloud Storage bucket, and restore on boot.

How it works
- GAWAH_BACKUP_BUCKET names a bucket Garv has created. Credentials come from ADC (the Cloud Run service account);
  there are no keys. With the variable unset this module only logs one warning and does nothing.
- Every 5 minutes, and once more at shutdown, each database file is copied with SQLite's online backup API (a
  consistent copy even while the app is writing), checked, and uploaded under snapshots/<UTC time>/ together with a
  manifest.json (sizes and SHA-256) that is written last, so a half-uploaded snapshot is never picked for a restore.
  An unchanged database is not uploaded again. New dial photos are uploaded once each, under photos/.
- On boot, when the local database is missing or holds no records, the newest complete snapshot is downloaded,
  verified against its manifest, put in place, and then the seal chain is verified and the result logged.
- If the bucket cannot be reached at boot, backups stay paused until a restore has been tried again, so a fresh empty
  database can never be uploaded as "the latest".
- It never creates a bucket, never changes bucket settings and never deletes anything. Set a lifecycle rule on the
  bucket (for example delete after 30 days) to cap old snapshots.

When DATABASE_URL is set (hosted Postgres) the main database is not a local file: only usage.db and the photos are
copied, and the database's own backups are the host's job.
"""
import asyncio
import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
from contextlib import asynccontextmanager, closing, suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from .. import config, obs

log = logging.getLogger("gawah.backup")

DB_NAME = "bolo.db"
USAGE_DB_NAME = "usage.db"
SHUTDOWN_TIMEOUT_S = 8  # Cloud Run gives a stopping container about 10 seconds
KEEP_RESTORE_CANDIDATES = 5  # newest snapshots tried before giving up
PHOTO_NAME = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp)$")
DIAL_REF_REL = re.compile(r"^[a-zA-Z0-9_-]+/[0-9a-f]{32}\.(jpg|png|webp)$")
BRANDING_REL = re.compile(r"^[a-zA-Z0-9_-]{1,64}/(brand\.json|logo\.(jpg|png|webp))$")

_lock = threading.Lock()  # one backup or restore at a time
_warned = False
_restore_pending = False
_last_digest: str | None = None
_branding_sent: dict[str, str] = {}  # branding file -> hash last uploaded (these files are replaced in place)
_storage = None
_storage_factory = None
_status: dict = {"enabled": False, "last_backup_at": None, "last_backup_ok": None, "last_error": None,
                 "restore_pending": False, "last_restore": None}


# ---- storage: a tiny interface so tests can use a fake bucket ----

class Storage(Protocol):
    def list_names(self, prefix: str) -> list[str]: ...
    def upload_file(self, local: Path, name: str) -> None: ...
    def upload_text(self, name: str, text: str) -> None: ...
    def download_file(self, name: str, local: Path) -> None: ...
    def read_text(self, name: str) -> str: ...


class GcsStorage:
    """google-cloud-storage with ADC. Only reads, lists and writes objects; it never creates or alters a bucket."""

    def __init__(self, bucket_name: str):
        from google.cloud import storage  # imported late: the import is slow and unneeded when backups are off
        self._client = storage.Client()
        self._name = bucket_name
        self._bucket = self._client.bucket(bucket_name)  # no API call, so no permission beyond object access

    def list_names(self, prefix):
        return [b.name for b in self._client.list_blobs(self._name, prefix=prefix, timeout=60)]

    def upload_file(self, local, name):
        self._bucket.blob(name).upload_from_filename(str(local), timeout=120)

    def upload_text(self, name, text):
        self._bucket.blob(name).upload_from_string(text, content_type="application/json", timeout=60)

    def download_file(self, name, local):
        self._bucket.blob(name).download_to_filename(str(local), timeout=120)

    def read_text(self, name):
        return self._bucket.blob(name).download_as_text(timeout=60)


def set_storage_factory(factory) -> None:
    """Tests (and nothing else) install a fake: factory() returns a Storage. None restores the real one."""
    global _storage, _storage_factory
    _storage, _storage_factory = None, factory


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        _storage = _storage_factory() if _storage_factory else GcsStorage(config.backup_bucket())
    return _storage


def reset_state() -> None:
    """For tests: forget everything this process remembers about backups."""
    global _warned, _restore_pending, _last_digest
    _warned, _restore_pending, _last_digest = False, False, None
    _branding_sent.clear()
    _status.update(enabled=False, last_backup_at=None, last_backup_ok=None, last_error=None,
                   restore_pending=False, last_restore=None)


def status() -> dict:
    return {**_status, "bucket_configured": bool(config.backup_bucket()),
            "interval_seconds": config.BACKUP_INTERVAL_S}


# ---- local database helpers ----

def _pg() -> bool:
    return bool(os.environ.get("DATABASE_URL", "").strip())


def _db_names() -> tuple[str, ...]:
    return (USAGE_DB_NAME,) if _pg() else (DB_NAME, USAGE_DB_NAME)


def enable_wal() -> None:
    """Write-ahead logging: readers no longer block the writer, and a crash cannot leave a torn file. The mode is stored
    in the database file, so setting it once is enough for every later connection."""
    if _pg():
        return
    try:
        with closing(sqlite3.connect(config.data_dir() / DB_NAME, timeout=10)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error as error:
        obs.log_event(log, logging.ERROR, "wal_failed", error=type(error).__name__)


def has_records(path: Path) -> bool:
    """True when the SQLite file holds at least one register record, downtime, review, entry, register, station,
    or real account/factory. A missing, zero-byte or demo-factory-only file counts as empty."""
    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        with closing(sqlite3.connect(path, timeout=10)) as conn:
            checks = (
                "SELECT 1 FROM rows LIMIT 1",
                "SELECT 1 FROM downtime LIMIT 1",
                "SELECT 1 FROM reviews LIMIT 1",
                "SELECT 1 FROM entries LIMIT 1",
                "SELECT 1 FROM registers LIMIT 1",
                "SELECT 1 FROM stations LIMIT 1",
                "SELECT 1 FROM users LIMIT 1",
                "SELECT 1 FROM devices LIMIT 1",
                "SELECT 1 FROM factories WHERE demo = 0 LIMIT 1",
            )
            for sql in checks:
                with suppress(sqlite3.OperationalError):  # table not created yet
                    if conn.execute(sql).fetchone():
                        return True
    except sqlite3.DatabaseError:
        return False  # unreadable: treat as empty so a good backup can replace it (the old file is kept aside)
    return False


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_sqlite(source: Path, target: Path) -> None:
    """A consistent copy through SQLite's online backup API, then an integrity check on the copy."""
    with closing(sqlite3.connect(source, timeout=10)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
        result = dst.execute("PRAGMA quick_check").fetchone()
        if not result or result[0] != "ok":
            raise sqlite3.DatabaseError("the backup copy failed its integrity check")


# ---- backup ----

def _photos_dir() -> Path:
    return config.data_dir() / "photos"


def _photo_names() -> list[str]:
    root = _photos_dir()
    return sorted(p.name for p in root.iterdir() if PHOTO_NAME.match(p.name)) if root.is_dir() else []


def _dial_refs_dir() -> Path:
    return config.data_dir() / "accuracy_dial_refs"


def _dial_ref_names() -> list[str]:
    root = _dial_refs_dir()
    if not root.is_dir():
        return []
    found = []
    for factory_dir in root.iterdir():
        if not factory_dir.is_dir():
            continue
        for p in factory_dir.iterdir():
            if p.is_file():
                rel = f"{factory_dir.name}/{p.name}"
                if DIAL_REF_REL.match(rel):
                    found.append(rel)
    return sorted(found)


def _branding_dir() -> Path:
    return config.data_dir() / "branding"


def _branding_names() -> list[str]:
    """<factory id>/brand.json and <factory id>/logo.<ext> for every factory that set a name or a logo."""
    root = _branding_dir()
    if not root.is_dir():
        return []
    found = []
    for factory_dir in root.iterdir():
        if factory_dir.is_dir():
            for p in factory_dir.iterdir():
                rel = f"{factory_dir.name}/{p.name}"
                if p.is_file() and BRANDING_REL.match(rel):
                    found.append(rel)
    return sorted(found)


def _upload_branding(storage: Storage, remote_prefix: str) -> int:
    """Branding files are replaced in place (a new logo keeps its name), so upload again whenever the content changed."""
    uploaded = 0
    for name in _branding_names():
        path = _branding_dir() / name
        digest = _sha256(path)
        if _branding_sent.get(name) != digest:
            storage.upload_file(path, remote_prefix + name)
            _branding_sent[name] = digest
            uploaded += 1
    return uploaded


def _upload_missing_files(storage: Storage, local_root: Path, remote_prefix: str, names: list[str]) -> int:
    if not names:
        return 0
    have = {n[len(remote_prefix):] for n in storage.list_names(remote_prefix) if n.startswith(remote_prefix)}
    uploaded = 0
    for name in names:
        if name not in have:
            storage.upload_file(local_root / name, remote_prefix + name)
            uploaded += 1
    return uploaded


def backup_once() -> dict:
    """One backup pass. Returns {"ok", "uploaded", "snapshot", "photos", "dial_refs", "skipped"}; never raises."""
    global _last_digest
    result = {"ok": False, "uploaded": False, "snapshot": None, "photos": 0, "dial_refs": 0, "branding": 0, "skipped": None}
    if not config.backup_bucket():
        result["skipped"] = "no_bucket"
        return result
    with _lock:
        if _restore_pending:
            result["skipped"] = "restore_pending"
            obs.log_event(log, logging.WARNING, "backup_skipped", reason="restore_pending")
            return result
        try:
            storage, prefix = get_storage(), config.backup_prefix()
            tmp = config.data_dir() / ".backup-tmp"
            tmp.mkdir(exist_ok=True)
            files = {}
            for name in _db_names():
                source = config.data_dir() / name
                if not source.is_file():
                    continue
                copy = tmp / name
                copy.unlink(missing_ok=True)
                snapshot_sqlite(source, copy)
                if name == DB_NAME and not has_records(copy):
                    copy.unlink(missing_ok=True)  # a database with no records is never "the latest backup"
                    files = {}
                    break
                files[name] = {"path": copy, "sha256": _sha256(copy), "bytes": copy.stat().st_size}
            result["photos"] = _upload_missing_files(storage, _photos_dir(), prefix + "photos/", _photo_names())
            # Dial reference photos are backed up; accuracy_audio/ is NEVER backed up for privacy.
            result["dial_refs"] = _upload_missing_files(
                storage, _dial_refs_dir(), prefix + "accuracy_dial_refs/", _dial_ref_names()
            )
            result["branding"] = _upload_branding(storage, prefix + "branding/")  # logos and Hindi names
            digest = hashlib.sha256(json.dumps({n: f["sha256"] for n, f in files.items()}, sort_keys=True).encode()).hexdigest()
            if files and digest != _last_digest:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                folder = f"{prefix}snapshots/{stamp}/"
                for name, f in files.items():
                    storage.upload_file(f["path"], folder + name)
                manifest = {"version": 1, "created_at": stamp,
                            "files": {n: {"sha256": f["sha256"], "bytes": f["bytes"]} for n, f in files.items()}}
                storage.upload_text(folder + "manifest.json", json.dumps(manifest))  # last: marks it complete
                _last_digest = digest
                result.update(uploaded=True, snapshot=folder)
            else:
                result["skipped"] = "unchanged" if files else "nothing_to_back_up"
            for f in files.values():
                f["path"].unlink(missing_ok=True)
            result["ok"] = True
            _status.update(last_backup_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                           last_backup_ok=True, last_error=None)
            obs.log_event(log, logging.INFO, "backup_done", uploaded=result["uploaded"], photos=result["photos"],
                          dial_refs=result["dial_refs"], branding=result["branding"], skipped=result["skipped"])
        except Exception as error:  # a failed backup must never stop the app; it is retried on the next tick
            _status.update(last_backup_ok=False, last_error=type(error).__name__)
            obs.log_event(log, logging.ERROR, "backup_failed", error=type(error).__name__)
    return result


# ---- restore ----

def restore_if_needed() -> dict:
    """On boot: when the local database is missing or empty, bring back the newest good snapshot, then verify the seal."""
    global _restore_pending
    out = {"restored": False, "reason": None}
    if not config.backup_bucket():
        out["reason"] = "no_bucket"
        return out
    with _lock:
        local = config.data_dir() / DB_NAME
        if not _pg() and has_records(local):
            _restore_pending = False
            out["reason"] = "local_database_has_records"
            return out
        try:
            storage, prefix = get_storage(), config.backup_prefix()
            names = storage.list_names(prefix + "snapshots/")
        except Exception as error:
            _restore_pending = True
            _status.update(restore_pending=True, last_error=type(error).__name__)
            obs.log_event(log, logging.ERROR, "restore_bucket_unreachable", error=type(error).__name__,
                          note="backups are paused until a restore has been tried again")
            out["reason"] = "bucket_unreachable"
            return out
        manifests = sorted((n for n in names if n.endswith("/manifest.json")), reverse=True)
        if not manifests:
            _restore_pending = False
            out["reason"] = "no_backup_found"
            obs.log_event(log, logging.INFO, "restore_none", note="the bucket has no snapshot yet; starting fresh")
            return out
        for manifest_name in manifests[:KEEP_RESTORE_CANDIDATES]:
            try:
                _restore_snapshot(storage, prefix, manifest_name)
            except Exception as error:
                obs.log_event(log, logging.ERROR, "restore_snapshot_failed", snapshot=manifest_name,
                              error=type(error).__name__)
                continue
            _restore_pending = False
            out.update(restored=True, reason="restored", snapshot=manifest_name.rsplit("/", 1)[0])
            break
        else:
            _restore_pending = True
            out["reason"] = "all_snapshots_failed"
        _status["restore_pending"] = _restore_pending
    if out["restored"]:
        out["seal"] = verify_seal()
        _status["last_restore"] = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                   "snapshot": out["snapshot"], "seal": out["seal"]}
    return out


def _restore_snapshot(storage: Storage, prefix: str, manifest_name: str) -> None:
    manifest = json.loads(storage.read_text(manifest_name))
    folder = manifest_name.rsplit("/", 1)[0] + "/"
    data = config.data_dir()
    tmp = data / ".restore-tmp"
    tmp.mkdir(exist_ok=True)
    fetched = {}
    if not _pg() and DB_NAME not in manifest["files"]:
        raise ValueError("snapshot has no register database")
    for name, meta in manifest["files"].items():
        if name not in (DB_NAME, USAGE_DB_NAME) or (name == DB_NAME and _pg()):
            continue
        if name == USAGE_DB_NAME and (data / name).is_file() and (data / name).stat().st_size > 0:
            continue  # keep the local usage history; only the register is precious
        part = tmp / name
        part.unlink(missing_ok=True)
        storage.download_file(folder + name, part)
        if _sha256(part) != meta["sha256"]:
            raise ValueError("downloaded file does not match its manifest")
        with closing(sqlite3.connect(part)) as conn:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("downloaded database failed its integrity check")
        fetched[name] = part
    for name, part in fetched.items():  # every file verified: now swap them in
        target = data / name
        if target.is_file() and target.stat().st_size > 0:
            os.replace(target, data / (name + ".before-restore"))  # keep the unreadable or empty one aside
        for suffix in ("-wal", "-shm"):
            (data / (name + suffix)).unlink(missing_ok=True)
        os.replace(part, target)
    # Photos: the seal covers their hashes, so bring back any that are missing.
    photos = _photos_dir()
    photos.mkdir(exist_ok=True)
    for remote in storage.list_names(prefix + "photos/"):
        base = remote.rsplit("/", 1)[-1]
        if PHOTO_NAME.match(base) and not (photos / base).exists():
            storage.download_file(remote, photos / base)
    # Dial reference photos: restore any that are missing so dial_knowledge paths stay valid.
    dial_refs = _dial_refs_dir()
    dial_prefix = prefix + "accuracy_dial_refs/"
    for remote in storage.list_names(dial_prefix):
        rel = remote[len(dial_prefix):] if remote.startswith(dial_prefix) else ""
        if DIAL_REF_REL.match(rel):
            target = dial_refs / rel
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                storage.download_file(remote, target)
    # Branding (Hindi name, logo): restore any file that is missing.
    branding_prefix = prefix + "branding/"
    for remote in storage.list_names(branding_prefix):
        rel = remote[len(branding_prefix):] if remote.startswith(branding_prefix) else ""
        if BRANDING_REL.match(rel):
            target = _branding_dir() / rel
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                storage.download_file(remote, target)
    enable_wal()


def verify_seal() -> dict:
    """Walk the seal chain of the restored database and log the verdict. A broken chain is reported, not repaired."""
    try:
        from . import seal
        verdict = seal.verify()
        out = {"ok": verdict.ok, "checked": verdict.checked, "broken_at": verdict.broken_at}
    except Exception as error:
        out = {"ok": False, "checked": 0, "broken_at": None, "error": type(error).__name__}
    obs.log_event(log, logging.INFO if out["ok"] else logging.ERROR, "seal_verify_after_restore", **out)
    return out


# ---- wiring into the app ----

def _warn_disabled_once() -> None:
    global _warned
    if not _warned:
        _warned = True
        obs.log_event(log, logging.WARNING, "backup_disabled",
                      note="GAWAH_BACKUP_BUCKET is not set: records are kept only on this server's disk and are lost "
                           "when the container restarts")


def startup() -> None:
    """Blocking part of boot: WAL, then restore. Run in a thread."""
    if not config.backup_bucket():
        _warn_disabled_once()
        _status["enabled"] = False
        enable_wal()
        return
    _status["enabled"] = True
    restore_if_needed()
    enable_wal()


def tick() -> None:
    """One scheduled pass: retry a pending restore, back up, and purge expired consented audio."""
    if config.backup_bucket():
        if _restore_pending:
            restore_if_needed()
        backup_once()
    try:
        from ..accuracy import consent as accuracy_consent

        purged = accuracy_consent.purge_expired()
        if purged:
            obs.log_event(log, logging.INFO, "expired_audio_purged", count=purged)
    except Exception as error:
        obs.log_event(log, logging.ERROR, "audio_purge_failed", error=type(error).__name__)


async def _loop(interval: float) -> None:
    while True:
        await asyncio.sleep(interval)
        await asyncio.to_thread(tick)


@asynccontextmanager
async def lifespan_hook(interval: float | None = None):
    """Use inside the app lifespan: restore on boot, back up and purge audio on timer, back up at shutdown."""
    await asyncio.to_thread(startup)
    task = asyncio.create_task(_loop(interval or config.BACKUP_INTERVAL_S))
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if config.backup_bucket():
            with suppress(Exception):
                await asyncio.wait_for(asyncio.to_thread(backup_once), SHUTDOWN_TIMEOUT_S)
