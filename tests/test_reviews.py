"""Supervisor reviews through the public store, HTTP and chain interfaces."""
import os

import pytest
from fastapi.testclient import TestClient

from server import config
from server.domain.contracts import WitnessResult
from server.main import app
from server.store import db, seal


@pytest.fixture(autouse=True)
def fresh_store(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)


def record(status="mismatch", reading=195):
    return db.add_row(config.STATION, dict(batch_no=14, machine="Oven 1", temperature_c=180,
                                         rejects=2, transcript="test", source="typed", audio_url=None),
                      witness=WitnessResult(status=status, reading=reading,
                                            legible=reading is not None, reason="test"))


def test_review_is_a_new_sealed_entry_preserving_the_record():
    from server.store import reviews

    row = record()
    saved = reviews.create(row["id"], reviews.ReviewIn(decision="accept_spoken", reviewer="Sunita"))
    assert saved["temperature_c"] == 180
    assert saved["row_id"] == row["id"]
    assert saved["prev_hash"] == row["seal_hash"]
    assert len(saved["seal_hash"]) == 64
    original = db.query("SELECT * FROM rows WHERE id = ?", (row["id"],))[0]
    assert original == row
    assert seal.verify().ok
    assert seal.verify().checked == 7


@pytest.mark.parametrize("decision,expected", [("accept_spoken", 180), ("accept_dial", 195), ("reject", None)])
def test_supervisor_can_clear_and_retrieve_each_decision(decision, expected):
    row = record()
    client = TestClient(app)
    response = client.post(f"/api/rows/{row['id']}/review", json={"decision": decision, "reviewer": "Sunita"})
    assert response.status_code == 200
    saved = response.json()
    assert saved["temperature_c"] == expected
    listed = client.get("/api/rows").json()["rows"][0]
    assert listed["review"] == {k: saved[k] for k in ("decision", "temperature_c", "reviewer", "created_at", "seal_hash")}
    assert listed["needs_review"] is True
    assert listed["seal_hash"] == row["seal_hash"]
    assert client.get("/api/seal/verify").json()["ok"] is True


@pytest.mark.parametrize("scenario,status", [("missing", 404), ("unflagged", 409), ("duplicate", 409),
                                             ("unreadable", 422), ("wrong_temperature", 422)])
def test_review_http_errors_do_not_append_a_seal(scenario, status):
    client = TestClient(app)
    row = record("match" if scenario == "unflagged" else "unreadable" if scenario == "unreadable" else "mismatch",
                 None if scenario == "unreadable" else 195)
    payload = {"decision": "accept_dial", "reviewer": "Sunita"}
    if scenario == "duplicate":
        assert client.post(f"/api/rows/{row['id']}/review", json=payload).status_code == 200
    if scenario == "wrong_temperature":
        payload["temperature_c"] = 99
    before = seal.verify().checked
    response = client.post(f"/api/rows/{99999 if scenario == 'missing' else row['id']}/review", json=payload)
    assert response.status_code == status
    assert seal.verify().ok and seal.verify().checked == before


@pytest.mark.parametrize("column,value", [("row_id", 1), ("decision", "reject"), ("temperature_c", 99),
                                         ("note", "altered"), ("reviewer", "Someone else"),
                                         ("created_at", "2020-01-01T00:00:00Z"),
                                         ("prev_hash", "e" * 64), ("seal_hash", "f" * 64)])
def test_tampering_with_review_breaks_the_chain(column, value):
    from server.store import reviews

    row = record()
    saved = reviews.create(row["id"], reviews.ReviewIn(decision="accept_spoken", reviewer="Sunita"))
    if column == "decision":
        # Keep the altered row valid under the reject/null SQL constraint.
        db.query("UPDATE reviews SET decision = ?, temperature_c = NULL WHERE id = ?", (value, saved["id"]))
    else:
        db.query(f"UPDATE reviews SET {column} = ? WHERE id = ?", (value, saved["id"]))
    result = TestClient(app).get("/api/seal/verify").json()
    assert result["ok"] is False
    assert (result["broken_at"], result["broken_kind"]) == (saved["id"], "review")


@pytest.mark.parametrize("changes", [{"decision": "edit"}, {"reviewer": ""}, {"reviewer": "   "},
                                     {"reviewer": "x" * 61}, {"note": "x" * 201},
                                     {"temperature_c": 180.5}, {"temperature_c": True}])
def test_invalid_review_input_is_rejected(changes):
    row = record()
    payload = {"decision": "accept_spoken", "reviewer": "Sunita", **changes}
    assert TestClient(app).post(f"/api/rows/{row['id']}/review", json=payload).status_code == 422
    assert seal.verify().checked == 6


def test_review_listing_uses_its_own_day_and_record_summary_survives_export(monkeypatch):
    from datetime import datetime, timezone
    from server.store import reviews

    monkeypatch.setattr(db, "now", lambda: datetime(2026, 12, 1, 12, tzinfo=timezone.utc))
    row = record()
    monkeypatch.setattr(db, "now", lambda: datetime(2026, 12, 4, 12, tzinfo=timezone.utc))
    saved = reviews.create(row["id"], reviews.ReviewIn(decision="reject", reviewer="Sunita", note="Discard batch"))
    client = TestClient(app)
    assert client.get("/api/reviews?from=2026-12-04&to=2026-12-04").json()["reviews"] == [saved]
    assert client.get("/api/reviews?from=2026-12-01&to=2026-12-01").json()["reviews"] == []
    exported = client.get("/api/rows.json?from=2026-12-01&to=2026-12-01").json()["rows"][-1]
    assert exported["review"]["decision"] == "reject"
    assert client.get("/api/reviews?from=2026-12-05&to=2026-12-01").status_code == 422


def test_parallel_reviews_only_clear_once_and_mixed_writes_keep_one_chain():
    from concurrent.futures import ThreadPoolExecutor
    from server.domain.contracts import DowntimeIn
    from server.store import reviews

    row = record()
    data = reviews.ReviewIn(decision="accept_spoken", reviewer="Sunita")

    def clear(_):
        try:
            return reviews.create(row["id"], data)
        except reviews.ReviewError as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(clear, range(4)))
    assert sum(isinstance(r, dict) for r in results) == 1
    assert results.count(409) == 3

    def observe(i):
        if i % 2:
            return db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 1", minutes=10,
                                             reason_code="power_cut", source="typed"))
        return reviews.create(record()["id"], data)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(observe, range(8)))
    assert seal.verify().ok
    assert seal.verify().checked == 19


def test_additive_review_migration_preserves_existing_record_seals():
    row = record()
    # Simulate a release database which predates the additive reviews table.
    db.query("DROP TABLE reviews")
    assert db.list_rows(0, 200)[0] == row
    assert seal.verify().ok and seal.verify().checked == 6


def test_optional_fields_and_length_limits_are_saved_without_changing_the_decision():
    row = record()
    payload = {"decision": "accept_spoken", "temperature_c": 180, "reviewer": "x" * 60, "note": "n" * 200}
    response = TestClient(app).post(f"/api/rows/{row['id']}/review", json=payload)
    assert response.status_code == 200
    assert all(response.json()[key] == value for key, value in payload.items())
    assert seal.verify().ok


@pytest.mark.skipif(not os.environ.get("GAWAH_TEST_PG_URL"), reason="GAWAH_TEST_PG_URL not set")
def test_postgres_reviews_share_chain_and_detect_tampering(monkeypatch):
    """Opt-in throwaway database, matching the existing Postgres test gate."""
    import psycopg
    from server.domain.contracts import DowntimeIn
    from server.store import reviews

    url = os.environ["GAWAH_TEST_PG_URL"]
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS reviews")
        conn.execute("DROP TABLE IF EXISTS downtime")
        conn.execute("DROP TABLE IF EXISTS rows")
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr(db, "_pg_ready", False)
    row = record()
    saved = reviews.create(row["id"], reviews.ReviewIn(decision="accept_dial", reviewer="Sunita"))
    down = db.add_downtime(DowntimeIn(station_id="oven-line", machine="Oven 1", minutes=10,
                                    reason_code="power_cut", source="typed"))
    assert saved["prev_hash"] == row["seal_hash"]
    assert down["prev_hash"] == saved["seal_hash"]
    assert seal.verify().ok and seal.verify().checked == 8
    with pytest.raises(reviews.ReviewError) as exc:
        reviews.create(row["id"], reviews.ReviewIn(decision="reject", reviewer="Sunita"))
    assert exc.value.status_code == 409
    db.query("UPDATE reviews SET reviewer = ? WHERE id = ?", ("Changed", saved["id"]))
    result = seal.verify()
    assert not result.ok and result.broken_kind == "review"


def test_reviews_extreme_dates_are_422_not_500():
    from server.main import app
    client = TestClient(app)
    assert client.get("/api/reviews?from=0001-01-01").status_code == 422
    assert client.get("/api/reviews?to=9999-12-31").status_code == 422
