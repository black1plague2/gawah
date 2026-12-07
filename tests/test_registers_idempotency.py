"""Idempotency-Key on POST /api/entries and POST /api/rows: a repeat gets the first answer and saves nothing new."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from registers_fixtures import make_app, setup_factory
from server.store import db

KEY = "0b7f3c1e-5a52-4f0e-9d0a-1c1d6e8f2a11"
HEAD = {"x-test-factory": "acme", "Idempotency-Key": KEY}
ROW = {"station_id": "oven-line", "batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3,
       "transcript": "", "source": "typed"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    c = TestClient(make_app())
    setup_factory(c, "acme")
    return c


def entry(downtime=20):
    return {"register_id": "maintenance", "station_id": "line-3",
            "values": {"machine": "Press 1", "repaired": True, "downtime_min": downtime}}


def count(table="entries"):
    return db.query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]


def test_a_repeat_returns_the_first_result_and_saves_nothing_new(client):
    first = client.post("/api/entries", json=entry(), headers=HEAD)
    again = client.post("/api/entries", json=entry(), headers=HEAD)
    assert first.status_code == again.status_code == 201
    assert again.json() == first.json()
    assert again.headers["Idempotent-Replay"] == "true" and "Idempotent-Replay" not in first.headers
    assert count() == 1


def test_a_repeat_with_a_changed_body_still_gets_the_first_result(client):
    """The key names the attempt, not the content: a phone resending after a timeout sends what it queued."""
    first = client.post("/api/entries", json=entry(20), headers=HEAD).json()
    again = client.post("/api/entries", json=entry(45), headers=HEAD).json()
    assert again == first and again["values"]["downtime_min"] == 20


def test_different_keys_make_different_entries(client):
    client.post("/api/entries", json=entry(), headers=HEAD)
    client.post("/api/entries", json=entry(), headers={**HEAD, "Idempotency-Key": KEY + "-2"})
    client.post("/api/entries", json=entry(), headers={"x-test-factory": "acme"})  # no key at all: always saved
    client.post("/api/entries", json=entry(), headers={"x-test-factory": "acme"})
    assert count() == 4


def test_no_key_never_dedupes(client):
    client.post("/api/entries", json=entry(), headers={"x-test-factory": "acme"})
    client.post("/api/entries", json=entry(), headers={"x-test-factory": "acme"})
    assert count() == 2


@pytest.mark.parametrize("bad", ["short", "has space in it!", "x" * 129, "a/b/c/d/e/f/g/h"])
def test_a_bad_key_is_refused(client, bad):
    r = client.post("/api/entries", json=entry(), headers={"x-test-factory": "acme", "Idempotency-Key": bad})
    assert r.status_code == 422 and r.json()["error"] == "invalid_idempotency_key"
    assert count() == 0


def test_a_failed_request_is_not_remembered_so_the_fixed_one_can_follow(client):
    bad = client.post("/api/entries", json=entry(downtime=5000), headers=HEAD)
    assert bad.status_code == 422
    good = client.post("/api/entries", json=entry(), headers=HEAD)
    assert good.status_code == 201 and count() == 1


def test_the_same_key_in_two_factories_is_two_keys(client):
    setup_factory(client, "other")
    a = client.post("/api/entries", json=entry(), headers=HEAD)
    b = client.post("/api/entries", json=entry(), headers={**HEAD, "x-test-factory": "other"})
    assert a.status_code == b.status_code == 201
    assert count() == 2 and not b.headers.get("Idempotent-Replay")


def test_two_simultaneous_requests_with_one_key_save_once(client):
    def send(_):
        c = TestClient(make_app())
        return c.post("/api/entries", json=entry(), headers=HEAD)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(send, range(8)))
    assert {r.status_code for r in results} == {201}
    assert len({r.json()["id"] for r in results}) == 1
    assert count() == 1
    assert sum("Idempotent-Replay" in r.headers for r in results) == 7


def test_rows_accept_the_key_too(client):
    head = {"Idempotency-Key": KEY}  # the original station belongs to the default factory
    first = client.post("/api/rows", json=ROW, headers=head)
    again = client.post("/api/rows", json=ROW, headers=head)
    assert first.status_code == again.status_code == 201
    assert again.json() == first.json() and again.headers["Idempotent-Replay"] == "true"
    assert count("rows") == 6  # the five seed rows and one new


def test_rows_key_is_separate_from_the_entries_key(client):
    client.post("/api/entries", json=entry(), headers={**HEAD, "x-test-factory": "acme"})
    r = client.post("/api/rows", json=ROW, headers={"Idempotency-Key": KEY})
    assert r.status_code == 201 and count("rows") == 6  # the entries key did not swallow the row


def test_simultaneous_rows_with_one_key_save_once(client):
    def send(_):
        return TestClient(make_app()).post("/api/rows", json=ROW, headers={"Idempotency-Key": KEY})

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(send, range(6)))
    assert {r.status_code for r in results} == {201} and len({r.json()["id"] for r in results}) == 1
    assert count("rows") == 6


def test_a_bad_row_key_is_refused_and_a_failed_row_is_not_remembered(client):
    assert client.post("/api/rows", json=ROW, headers={"Idempotency-Key": "no"}).status_code == 422
    assert client.post("/api/rows", json={**ROW, "temperature_c": 900}, headers={"Idempotency-Key": KEY}).status_code == 422
    assert client.post("/api/rows", json=ROW, headers={"Idempotency-Key": KEY}).status_code == 201
