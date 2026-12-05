"""Random valid chains: any single-column edit of any record makes verify() fail at that record."""
import os
import tempfile

import pytest
from hypothesis import given, settings, strategies as st

from server import config
from server.domain.contracts import DowntimeIn, WitnessResult
from server.store import db, reviews, seal

settings.register_profile("seal", max_examples=50, deadline=None)
cfg = settings.get_profile("seal")



@pytest.fixture(scope="module")
def monkeypatch_dir(tmp_path_factory):
    """Hypothesis reruns the body, so each example makes its own folder under one temp root."""
    old = os.environ.get("DATA_DIR")
    yield str(tmp_path_factory.mktemp("seal"))
    if old is None:
        os.environ.pop("DATA_DIR", None)
    else:
        os.environ["DATA_DIR"] = old

EDITS = {
    "rows": {"batch_no": 9999, "machine": "Oven 9", "temperature_c": 1, "rejects": 777, "transcript": "forged",
             "source": "live", "station_name": "X", "operator": "Eve", "witness_status": "match", "witness_reading": 5,
             "needs_review": 0, "temp_out_of_limit": 1, "rejects_over_limit": 1, "photo_url": "/p.png",
             "audio_url": "/samples/s1.m4a", "station_id": "other", "created_at": "2019-01-01T00:00:00Z",
             "photo_sha256": "a" * 64, "prev_hash": "b" * 64, "seal_hash": "c" * 64},
    "downtime": {"station_id": "other", "machine": "Oven 1", "minutes": 99, "reason_code": "breakdown",
                 "transcript": "forged", "source": "live", "created_at": "2019-01-01T00:00:00Z",
                 "prev_hash": "b" * 64, "seal_hash": "c" * 64},
    "reviews": {"decision": "accept_dial", "temperature_c": 1, "note": "forged", "reviewer": "Eve",
                "created_at": "2019-01-01T00:00:00Z", "prev_hash": "b" * 64, "seal_hash": "c" * 64},
}
KIND = {"rows": "row", "downtime": "downtime", "reviews": "review"}


def build(plan):
    """plan: list of 'row' | 'down' | 'review' actions; reviews need a flagged, unreviewed row."""
    pending = []
    for step in plan:
        if step == "row":
            row = db.add_row(config.STATION, dict(batch_no=len(pending) + 40, machine="Oven 1", temperature_c=180, rejects=1,
                                                  transcript="t", source="typed", audio_url=None),
                             witness=WitnessResult(status="mismatch", reading=195, legible=True, reason="t"))
            pending.append(row["id"])
        elif step == "down":
            db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 2", minutes=10 + len(pending),
                                       reason_code="power_cut", source="typed"))
        elif pending:
            reviews.create(pending.pop(0), reviews.ReviewIn(decision="accept_spoken", reviewer="Sunita"))


@cfg
@given(plan=st.lists(st.sampled_from(["row", "down", "review"]), min_size=1, max_size=8),
       table=st.sampled_from(["rows", "downtime", "reviews"]), data=st.data())
def test_any_single_column_edit_fails_at_that_record(monkeypatch_dir, plan, table, data):
    folder = tempfile.mkdtemp(dir=monkeypatch_dir)
    os.environ["DATA_DIR"] = folder
    os.environ.pop("DATABASE_URL", None)
    build(plan)
    assert seal.verify().ok
    records = db.query(f"SELECT * FROM {table}")
    if table != "rows":
        if not records:
            return
    # Never the last record of the whole chain being the only evidence: any record, tip included.
    target = data.draw(st.sampled_from(records))
    column = data.draw(st.sampled_from(sorted(EDITS[table])))
    new = EDITS[table][column]
    if new == target[column]:
        return
    db.query(f"UPDATE {table} SET {column} = ? WHERE id = ?", (new, target["id"]))
    result = seal.verify()
    assert not result.ok
    assert (result.broken_at, result.broken_kind) == (target["id"], KIND[table])
