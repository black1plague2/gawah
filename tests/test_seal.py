"""Seal behavior through the observation store and verification interface."""
from concurrent.futures import ThreadPoolExecutor

import pytest

from server import config
from server.domain.contracts import DowntimeIn
from server.store import db, seal


@pytest.fixture(autouse=True)
def fresh_store(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)


def record(batch=14):
    return db.add_row(config.STATION, dict(batch_no=batch, machine="Oven 1", temperature_c=180,
                                         rejects=2, transcript="test", source="typed", audio_url=None))


def stopped():
    return db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 2", minutes=20,
                                     reason_code="power_cut", source="typed"))


def test_seeds_and_interleaved_observations_share_one_chain():
    seeds = db.list_rows(0, 200)
    assert all(len(r["seal_hash"] or "") == 64 for r in seeds)
    assert seeds[-1]["prev_hash"] == "0" * 64
    down = stopped()
    row = record()
    assert down["prev_hash"] == seeds[0]["seal_hash"]
    assert row["prev_hash"] == down["seal_hash"]
    assert seal.verify().model_dump() == dict(ok=True, checked=7, broken_at=None, broken_kind=None)


@pytest.mark.parametrize("column,value", [("rejects", 99), ("transcript", "changed"),
                                         ("photo_sha256", "f" * 64), ("needs_review", 1),
                                         ("prev_hash", "e" * 64), ("seal_hash", "d" * 64)])
def test_tampered_record_reports_its_id(column, value):
    row = record()
    stopped()
    db.query(f"UPDATE rows SET {column} = ? WHERE id = ?", (value, row["id"]))
    result = seal.verify()
    assert not result.ok
    assert (result.broken_at, result.broken_kind) == (row["id"], "row")


def test_tampered_downtime_distinguishes_overlapping_ids():
    down = stopped()
    record()
    db.query("UPDATE downtime SET minutes = 99 WHERE id = ?", (down["id"],))
    result = seal.verify()
    assert not result.ok
    assert (result.broken_at, result.broken_kind) == (down["id"], "downtime")


def test_concurrent_first_inserts_and_mixed_writes_verify():
    def insert(i):
        return record(i + 20) if i % 2 else stopped()

    with ThreadPoolExecutor(max_workers=8) as pool:
        saved = list(pool.map(insert, range(24)))
    assert len({r["seal_hash"] for r in saved}) == 24
    assert seal.verify().model_dump() == dict(ok=True, checked=29, broken_at=None, broken_kind=None)


def test_backdated_observation_is_verified_in_insert_order(monkeypatch):
    from datetime import datetime, timezone

    first = record()
    monkeypatch.setattr(db, "now", lambda: datetime(2020, 1, 1, tzinfo=timezone.utc))
    last = stopped()
    assert last["prev_hash"] == first["seal_hash"]
    assert seal.verify().ok


def test_unsealed_history_is_reported_instead_of_claimed_verified():
    db.list_rows(0, 200)
    db.query("UPDATE rows SET seal_hash = NULL, prev_hash = NULL WHERE id = 1")
    result = seal.verify()
    assert not result.ok
    assert (result.broken_at, result.broken_kind) == (1, "row")


def test_deleting_an_interior_observation_breaks_the_chain():
    row = record()
    stopped()
    db.query("DELETE FROM rows WHERE id = ?", (row["id"],))
    assert not seal.verify().ok
