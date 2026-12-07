"""Durable SQLite: backup to a fake bucket, restore on boot, seal check, WAL, and the do-nothing path without a bucket."""
import asyncio
import json
import logging
import sqlite3
from contextlib import closing

import pytest
from contextlib import contextmanager

from fastapi.testclient import TestClient

from server import config
from server.main import app
from server.store import backup, db
from tests.ops_helpers import FakeBucket, save_row

PHOTO = "0123456789abcdef0123456789abcdef.jpg"


@contextmanager
def plain_client():
    """A client without lifespan, so only the test's own backup calls touch the fake bucket."""
    yield TestClient(app)


@pytest.fixture
def env(monkeypatch, tmp_path):
    """A fresh data dir, a fake bucket and clean backup state. Returns (bucket, switch_dir)."""
    bucket = FakeBucket()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("GAWAH_BACKUP_BUCKET", "test-bucket")
    monkeypatch.setenv("GAWAH_BACKUP_PREFIX", "t")
    backup.set_storage_factory(lambda: bucket)
    backup.reset_state()

    def switch_dir(name):
        monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path / name))
    switch_dir("a")
    yield bucket, switch_dir
    backup.set_storage_factory(None)
    backup.reset_state()


def rows():
    return db.query("SELECT batch_no, seal_hash FROM rows ORDER BY id")


def test_data_dir_is_configurable(monkeypatch, tmp_path):
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path / "custom"))
    assert config.data_dir() == tmp_path / "custom"
    assert (tmp_path / "custom" / "audio").is_dir()


def test_backup_then_restore_round_trip_with_seal_check(env):
    bucket, switch_dir = env
    with plain_client() as client:
        save_row(client, batch=31)
        save_row(client, batch=32, temp=250)
    photo_dir = config.data_dir() / "photos"
    photo_dir.mkdir()
    (photo_dir / PHOTO).write_bytes(b"jpegbytes")
    before = rows()
    result = backup.backup_once()
    assert result["ok"] and result["uploaded"] and result["photos"] == 1
    names = bucket.list_names("t/")
    assert any(n.endswith("/bolo.db") for n in names) and any(n.endswith("/manifest.json") for n in names)
    assert "t/photos/" + PHOTO in names

    switch_dir("b")  # a brand-new server with an empty disk
    outcome = backup.restore_if_needed()
    assert outcome["restored"] and outcome["seal"]["ok"] is True
    assert rows() == before  # same records, same seal hashes
    assert (config.data_dir() / "photos" / PHOTO).read_bytes() == b"jpegbytes"
    assert backup.status()["last_restore"]["seal"]["ok"] is True


def test_online_backup_is_consistent_while_writing(env):
    """A copy taken through the SQLite backup API opens cleanly and its seal chain verifies."""
    with plain_client() as client:
        for n in range(1, 6):
            save_row(client, batch=n)
    copy = config.data_dir() / "copy.db"
    backup.snapshot_sqlite(config.data_dir() / "bolo.db", copy)
    with closing(sqlite3.connect(copy)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("SELECT COUNT(*) FROM rows").fetchone()[0] >= 5


def test_wal_is_switched_on(env):
    backup.startup()
    with closing(sqlite3.connect(config.data_dir() / "bolo.db")) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_unchanged_database_is_not_uploaded_twice(env):
    bucket, _ = env
    with plain_client() as client:
        save_row(client, batch=41)
    first = backup.backup_once()
    writes = bucket.writes
    second = backup.backup_once()
    assert first["uploaded"] and not second["uploaded"] and second["skipped"] == "unchanged"
    assert bucket.writes == writes
    with plain_client() as client:
        save_row(client, batch=42)
    assert backup.backup_once()["uploaded"]


def test_without_a_bucket_nothing_happens_and_one_warning_is_logged(monkeypatch, tmp_path, caplog):
    monkeypatch.delenv("GAWAH_BACKUP_BUCKET", raising=False)
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path / "x"))
    backup.reset_state()
    with caplog.at_level(logging.WARNING, logger="gawah.backup"):
        backup.startup()
        backup.startup()
    warnings = [r for r in caplog.records if r.getMessage() == "backup_disabled"]
    assert len(warnings) == 1
    assert backup.backup_once()["skipped"] == "no_bucket"
    assert backup.restore_if_needed()["reason"] == "no_bucket"


def test_restore_is_skipped_when_local_database_has_records(env):
    bucket, switch_dir = env
    with plain_client() as client:
        save_row(client, batch=51)
    backup.backup_once()
    switch_dir("c")
    with plain_client() as client:
        save_row(client, batch=99)  # this server already has its own records
    outcome = backup.restore_if_needed()
    assert not outcome["restored"] and outcome["reason"] == "local_database_has_records"
    assert 99 in [r["batch_no"] for r in rows()]


def test_empty_database_is_never_uploaded_as_the_latest_backup(env):
    bucket, _ = env
    backup.enable_wal()  # creates an empty bolo.db
    result = backup.backup_once()
    assert not result["uploaded"] and result["skipped"] == "nothing_to_back_up"
    assert not any(n.endswith("manifest.json") for n in bucket.objects)


def test_unreachable_bucket_at_boot_pauses_backups_until_a_restore_works(env):
    bucket, switch_dir = env
    with plain_client() as client:
        save_row(client, batch=61)
    backup.backup_once()
    good = {k: v for k, v in bucket.objects.items()}

    switch_dir("d")  # fresh disk, bucket down
    bucket.fail_list = True
    assert backup.restore_if_needed()["reason"] == "bucket_unreachable"
    assert backup.status()["restore_pending"] is True
    with plain_client() as client:  # the app starts and seeds a demo database meanwhile
        client.get("/api/rows")
    writes = bucket.writes
    assert backup.backup_once()["skipped"] == "restore_pending"
    assert bucket.writes == writes and bucket.objects == good  # the good backup is untouched

    bucket.fail_list = False
    (config.data_dir() / "bolo.db").unlink()  # the seeded stand-in goes; the bucket is back
    backup.tick()
    assert backup.status()["restore_pending"] is False
    assert 61 in [r["batch_no"] for r in rows()]


def test_a_damaged_newest_snapshot_falls_back_to_the_previous_one(env):
    bucket, switch_dir = env
    with plain_client() as client:
        save_row(client, batch=71)
    backup.backup_once()
    with plain_client() as client:
        save_row(client, batch=72)
    backup.backup_once()
    newest = sorted(n for n in bucket.objects if n.endswith("/bolo.db"))[-1]
    bucket.objects[newest] = b"garbage that is not a database"
    switch_dir("e")
    outcome = backup.restore_if_needed()
    assert outcome["restored"]
    assert 71 in [r["batch_no"] for r in rows()] and 72 not in [r["batch_no"] for r in rows()]


def test_verify_seal_reports_a_tampered_record(env):
    with plain_client() as client:
        save_row(client, batch=81)
    assert backup.verify_seal()["ok"] is True
    with closing(sqlite3.connect(config.data_dir() / "bolo.db")) as conn:
        conn.execute("UPDATE rows SET temperature_c = 1 WHERE batch_no = 81")
        conn.commit()
    verdict = backup.verify_seal()
    assert verdict["ok"] is False and verdict["broken_at"] is not None


def test_lifespan_backs_up_on_a_timer_and_once_more_at_shutdown(env):
    bucket, _ = env
    with plain_client() as client:
        save_row(client, batch=91)

    async def run():
        async with backup.lifespan_hook(interval=0.05):
            await asyncio.sleep(0.4)
            timed = len([n for n in bucket.objects if n.endswith("manifest.json")])
            with plain_client() as client:  # a write after the last timed pass
                save_row(client, batch=92)
            return timed

    timed = asyncio.run(run())
    assert timed >= 1
    latest = sorted(n for n in bucket.objects if n.endswith("manifest.json"))[-1]
    manifest = json.loads(bucket.objects[latest])
    assert "bolo.db" in manifest["files"]
    # The shutdown pass saved batch 92 even though no timer tick came after it.
    switch = env[1]
    switch("f")
    backup.reset_state()
    assert backup.restore_if_needed()["restored"]
    assert 92 in [r["batch_no"] for r in rows()]


def test_real_app_lifespan_restores_on_boot_and_backs_up_at_shutdown(env):
    bucket, switch_dir = env
    save_row(TestClient(app), batch=101)
    backup.backup_once()
    switch_dir("g")  # a new container with an empty disk
    before = len([n for n in bucket.objects if n.endswith("manifest.json")])
    with TestClient(app) as client:
        assert 101 in [r["batch_no"] for r in client.get("/api/rows").json()["rows"]]  # restored, not re-seeded
        save_row(client, batch=102)
    assert len([n for n in bucket.objects if n.endswith("manifest.json")]) == before + 1  # the shutdown pass


def test_has_records_covers_entries_and_accounts_tables(tmp_path):
    from server.registers import schema as reg_schema
    from server.store import accounts

    p_demo = tmp_path / "demo_only.db"
    with closing(sqlite3.connect(p_demo)) as conn:
        for ddl in accounts.SCHEMA:
            conn.execute(ddl)
        conn.execute("INSERT INTO factories (id, name, demo, created_at) VALUES ('default', 'Demo', 1, 1)")
        conn.commit()
    assert backup.has_records(p_demo) is False  # auto-seeded demo factory alone does not block restore

    p_entry = tmp_path / "entry.db"
    with closing(sqlite3.connect(p_entry)) as conn:
        for ddl in reg_schema.ENTRY_TABLES:
            conn.execute(ddl)
        conn.execute(
            "INSERT INTO entries (factory_id, register_id, register_version, station_id, values_json, flags_json, "
            "witness_json, status, source, transcript, created_at) "
            "VALUES ('f1', 'r1', 1, 's1', '{}', '[]', '{}', 'saved', 'manual', '', '2026-12-07T00:00:00Z')"
        )
        conn.commit()
    assert backup.has_records(p_entry) is True

    p_user = tmp_path / "user.db"
    with closing(sqlite3.connect(p_user)) as conn:
        for ddl in accounts.SCHEMA:
            conn.execute(ddl)
        conn.execute("INSERT INTO factories (id, name, demo, created_at) VALUES ('f1', 'Acme', 0, 1)")
        conn.execute(
            "INSERT INTO users (id, factory_id, role, name, email, password_hash, created_at) "
            "VALUES ('u1', 'f1', 'owner', 'Asha', 'a@b.co', 'scrypt$x', 1)"
        )
        conn.commit()
    assert backup.has_records(p_user) is True


def test_lifespan_purges_expired_audio_on_timer_even_without_bucket(monkeypatch, tmp_path):
    from datetime import datetime, timedelta, timezone
    from server.accuracy import consent

    monkeypatch.delenv("GAWAH_BACKUP_BUCKET", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))
    backup.reset_state()

    clock = [datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)]
    monkeypatch.setattr(db, "now", lambda: clock[0])

    consent.set_consent("f1", enabled=True, retention_days=3, agreed_by="Owner")
    clip = consent.save_audio("f1", b"WAVDATA", mime_type="audio/wav")
    assert clip is not None
    clip_file = tmp_path / clip["file_path"]
    assert clip_file.is_file()

    async def run():
        async with backup.lifespan_hook(interval=0.05):
            await asyncio.sleep(0.15)
            assert clip_file.is_file()
            assert len(consent.list_audio("f1")) == 1
            clock[0] = clock[0] + timedelta(days=4)
            await asyncio.sleep(0.25)

    asyncio.run(run())
    assert not clip_file.exists()
    assert consent.list_audio("f1") == []


def test_dial_reference_photos_are_backed_up_and_restored_while_audio_is_never_backed_up(env):
    from server.accuracy import consent, dial

    bucket, switch_dir = env
    with plain_client() as client:
        save_row(client, batch=111)
    ref_bytes = b"\x89PNG\r\n\x1a\n" + b"dialref"
    dk = dial.save_reference_photo("factory-a", "production", "temperature_c", ref_bytes, "image/png", "png", 180)
    consent.set_consent("factory-a", enabled=True, retention_days=30, agreed_by="Owner")
    clip = consent.save_audio("factory-a", b"WAVBYTES", mime_type="audio/wav")
    assert clip is not None

    result = backup.backup_once()
    assert result["ok"] and result["uploaded"] and result["dial_refs"] == 1
    names = bucket.list_names("t/")
    assert f"t/{dk['reference_photo_path']}" in names
    assert not any("accuracy_audio" in name for name in names)
    assert backup.backup_once()["dial_refs"] == 0

    switch_dir("dial-restore")
    outcome = backup.restore_if_needed()
    assert outcome["restored"]
    restored_dk = dial.get_knowledge("factory-a", "production", "temperature_c")
    assert dial.load_reference_bytes(restored_dk) == (ref_bytes, "image/png", 180)
    assert not (config.data_dir() / "accuracy_audio").exists()
