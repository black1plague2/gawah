"""The seal over register entries: same SHA-256 chain, one chain per factory, and tampering is named."""
from concurrent.futures import ThreadPoolExecutor

import pytest

from server import config
from server.domain.contracts import DowntimeIn
from server.registers import entries, schema
from server.registers.entries import EntryIn
from server.store import db, seal

STATION = {"id": "line-3", "name": "Line 3", "machines": [{"name": "Press 1"}], "register_ids": ["production"]}
VALUES = {"batch_no": 14, "machine": "Press 1", "temperature_c": 180, "rejects": 3}


@pytest.fixture(autouse=True)
def fresh_store(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    from server.registers import store
    store.create_station("acme", STATION)
    store.create_station("other", STATION)


def make(factory="acme", batch=14, **changes):
    return entries.create(factory, EntryIn(register_id="production", station_id="line-3",
                                           values={**VALUES, "batch_no": batch}, **changes))


def test_entries_chain_together_and_verify():
    first, second, third = make(batch=1), make(batch=2), make(batch=3)
    assert first.prev_hash == "0" * 64
    assert second.prev_hash == first.seal_hash and third.prev_hash == second.seal_hash
    assert len(third.seal_hash) == 64
    assert seal.verify("acme").model_dump() == dict(ok=True, checked=3, broken_at=None, broken_kind=None)
    assert seal.verify("other").checked == 0


def test_entries_share_the_chain_with_rows_downtime_and_reviews_of_the_same_factory():
    seeds = db.list_rows(0, 200)
    down = db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 2", minutes=20, reason_code="power_cut",
                                      source="typed"))
    row = db.add_row(config.STATION, dict(batch_no=14, machine="Oven 1", temperature_c=180, rejects=2,
                                          transcript="t", source="typed", audio_url=None))
    from server.registers import store
    store.create_station("default", {**STATION, "id": "line-9"})
    e = entries.create("default", EntryIn(register_id="production", station_id="line-9", values=VALUES))
    assert e.prev_hash == row["seal_hash"] and row["prev_hash"] == down["seal_hash"]
    result = seal.verify("default")
    assert result.ok and result.checked == len(seeds) + 3


@pytest.mark.parametrize("column", [c for c in schema.ENTRY_COLUMNS if c != "factory_id"])
def test_editing_any_sealed_column_of_an_interior_entry_is_detected_and_named(column):
    victim, _, _ = make(batch=1), make(batch=2), make(batch=3)
    sample = {"register_version": 9, "worker_id": "w9", "status": "needs_review", "source": "offline",
              "values_json": '{"batch_no":99}', "flags_json": '["x"]', "witness_json": '{"x":1}',
              "client_created_at": "2026-01-01T00:00:00Z", "created_at": "2026-01-01T00:00:00Z"}
    new = sample.get(column, "changed")
    db.query(f"UPDATE entries SET {column} = ? WHERE id = ?", (new, victim.id))
    result = seal.verify("acme")
    assert not result.ok
    assert (result.broken_at, result.broken_kind) == (victim.id, "entry")


def test_the_seal_covers_every_stored_entry_column():
    stored = {r["name"] for r in db.query("PRAGMA table_info(entries)")}
    assert stored - {"id"} == set(schema.ENTRY_COLUMNS)


def test_deleting_an_interior_entry_is_detected():
    a, b, c = make(batch=1), make(batch=2), make(batch=3)
    db.query("DELETE FROM entries WHERE id = ?", (b.id,))
    result = seal.verify("acme")
    assert not result.ok and (result.broken_at, result.broken_kind) == (c.id, "entry")


def test_swapping_two_entries_ids_is_detected():
    a, b, c = make(batch=1), make(batch=2), make(batch=3)
    db.query("UPDATE entries SET id = 99 WHERE id = ?", (a.id,))
    db.query("UPDATE entries SET id = ? WHERE id = ?", (a.id, b.id))
    db.query("UPDATE entries SET id = ? WHERE id = 99", (b.id,))
    assert not seal.verify("acme").ok


def test_moving_an_entry_to_another_factory_breaks_both_chains():
    a, b, c = make(batch=1), make(batch=2), make(batch=3)
    db.query("UPDATE entries SET factory_id = 'other' WHERE id = ?", (b.id,))
    assert not seal.verify("acme").ok
    assert not seal.verify("other").ok


def test_the_chain_is_sealed_over_canonical_values_so_key_order_never_matters():
    a = entries.create("acme", EntryIn(register_id="production", station_id="line-3",
                                       values={"rejects": 3, "temperature_c": 180, "machine": "Press 1", "batch_no": 14}))
    assert a.values == VALUES
    assert db.query("SELECT values_json FROM entries")[0]["values_json"] == \
        '{"batch_no":14,"machine":"Press 1","rejects":3,"temperature_c":180}'


def test_concurrent_entries_keep_one_unforked_chain():
    def save(i):
        return make(batch=i + 1)

    with ThreadPoolExecutor(max_workers=8) as pool:
        saved = list(pool.map(save, range(16)))
    assert len({e.prev_hash for e in saved}) == 16  # nobody shared a predecessor
    assert seal.verify("acme").model_dump() == dict(ok=True, checked=16, broken_at=None, broken_kind=None)
