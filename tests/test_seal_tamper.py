"""Every sealed column of rows, downtime and reviews, plus deleted and swapped records."""
import pytest

from server import config
from server.domain.contracts import DowntimeIn, WitnessResult
from server.store import db, reviews, seal

KINDS = {"rows": ("row", db.COLUMNS), "downtime": ("downtime", db.DOWNTIME_COLUMNS),
         "reviews": ("review", db.REVIEW_COLUMNS)}
SEEDS = 5


@pytest.fixture(autouse=True)
def fresh_store(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)


def flagged(batch):
    return db.add_row(config.STATION, dict(batch_no=batch, machine="Oven 1", temperature_c=180, rejects=2,
                                           transcript="t", source="typed", audio_url=None),
                      witness=WitnessResult(status="mismatch", reading=195, legible=True, reason="t"))


def stopped(minutes):
    return db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 2", minutes=minutes,
                                     reason_code="power_cut", transcript="t", source="typed"))


@pytest.fixture
def chain():
    """Chain order after the seeds: row, downtime, review, row, downtime, review, row."""
    made = {"rows": [], "downtime": [], "reviews": []}
    made["rows"].append(flagged(31))
    made["downtime"].append(stopped(21))
    made["reviews"].append(reviews.create(made["rows"][0]["id"], reviews.ReviewIn(decision="accept_spoken", reviewer="Sunita", note="ok")))
    made["rows"].append(flagged(32))
    made["downtime"].append(stopped(22))
    made["reviews"].append(reviews.create(made["rows"][1]["id"], reviews.ReviewIn(decision="accept_dial", reviewer="Asha", note="dial")))
    made["rows"].append(flagged(33))
    assert seal.verify().ok
    return made


def other_value(table, column, old):
    """A different value that still satisfies the table's constraints."""
    special = {"decision": "accept_dial" if old == "accept_spoken" else "accept_spoken",
               "needs_review": 0 if old else 1, "witness_status": "match" if old != "match" else "none",
               "temp_out_of_limit": 0 if old else 1, "rejects_over_limit": 0 if old else 1,
               "row_id": 1, "reason_code": "breakdown", "reviewer": "Mallory", "note": "edited", "photo_url": "/x.png", "audio_url": "/samples/s1.m4a",
               "source": "live" if old != "live" else "typed", "station_id": "other-line", "created_at": "2020-01-01T00:00:00Z",
               "photo_sha256": "f" * 64, "seal_hash": "d" * 64, "prev_hash": "e" * 64}
    if column in special:
        return special[column]
    return old + 1 if isinstance(old, int) else (old or "") + "x"


def cases():
    out = []
    for table, (kind, columns) in KINDS.items():
        for column in columns:
            out.append((table, column))
    return out


@pytest.mark.parametrize("table,column", cases())
def test_editing_any_sealed_column_of_an_interior_record_is_detected_and_named(chain, table, column):
    target = chain[table][0]  # interior: later records of every kind follow it
    new = other_value(table, column, target[column])
    assert new != target[column]
    db.query(f"UPDATE {table} SET {column} = ? WHERE id = ?", (new, target["id"]))
    result = seal.verify()
    assert not result.ok
    assert (result.broken_at, result.broken_kind) == (target["id"], KINDS[table][0])


def test_the_seal_covers_every_stored_column():
    """A new column must be sealed or deliberately listed here."""
    # factory_id only picks which factory's chain a record is in. Moving a record to another factory leaves a gap
    # in the chain it left, which verify() reports. Register entries do seal it (tests/test_registers_seal.py).
    unsealed = {"id", "factory_id"}
    stored = {c for t in ("rows", "downtime", "reviews") for c in
              [r["name"] for r in db.query(f"PRAGMA table_info({t})")] if c not in unsealed}
    sealed = set(db.COLUMNS) | set(db.DOWNTIME_COLUMNS) | set(db.REVIEW_COLUMNS)
    assert stored <= sealed


@pytest.mark.parametrize("table", ["rows", "downtime", "reviews"])
def test_deleting_an_interior_record_is_detected_and_names_its_successor(chain, table):
    victim = chain[table][0]
    successor = next(r for t in chain.values() for r in t if r["prev_hash"] == victim["seal_hash"])
    successor_kind = next(KINDS[t][0] for t, rs in chain.items() if successor in rs)
    db.query(f"DELETE FROM {table} WHERE id = ?", (victim["id"],))
    result = seal.verify()
    assert not result.ok
    assert (result.broken_at, result.broken_kind) == (successor["id"], successor_kind)


@pytest.mark.parametrize("table", ["rows", "downtime", "reviews"])
def test_swapping_two_records_is_detected_at_the_first_of_them(chain, table):
    first, second = chain[table][0], chain[table][1]
    columns = [c for c in KINDS[table][1]]
    if table == "reviews":
        columns.remove("row_id")  # unique per record; the rest still trade places
    sets = ", ".join(f"{c} = ?" for c in columns)
    db.query(f"UPDATE {table} SET {sets} WHERE id = ?", tuple(second[c] for c in columns) + (first["id"],))
    db.query(f"UPDATE {table} SET {sets} WHERE id = ?", tuple(first[c] for c in columns) + (second["id"],))
    result = seal.verify()
    assert not result.ok
    # Rows and downtime keep valid hash links, so only the id order betrays the swap; reviews also
    # bind row_id, so the digest fails on whichever record now holds the earlier content.
    assert result.broken_kind == KINDS[table][0]
    assert result.broken_at == (second["id"] if table == "reviews" else first["id"])
