"""Worker app: the /s/{station} landing page, today's count, the prompt list, and the page's own files."""
import re

import pytest
from fastapi.testclient import TestClient

from server import config
from server.api import limits
from server.auth import passwords
from server.main import app
from tests.test_accounts import add_worker, new_client, post, signup, station_phone

STATION = {"id": "s1", "name": "Press line", "machines": [{"name": "M1"}], "register_ids": ["production"]}
ENTRY = {"station_id": "s1", "register_id": "production", "source": "manual",
         "values": {"batch_no": 7, "machine": "M1", "temperature_c": 180, "rejects": 1}}
NOT_FOUND = "यह मशीन नहीं मिली"


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(passwords, "N", 2 ** 10)
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "worker-secret-" + "x" * 40)
    monkeypatch.setattr(limits, "writes", limits.WriteLimiter())
    monkeypatch.setattr(limits, "signed_writes", limits.SignedWriteLimiter())


@pytest.fixture
def auth_on(monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    monkeypatch.setenv("GAWAH_DEMO_PUBLIC", "0")


def owner_with_station(name="Acme"):
    owner, _, _ = signup(factory_name=name)
    assert post(owner, "/api/stations", STATION).status_code == 201
    return owner


def signed_in_worker(owner):
    wid = add_worker(owner, "Ravi", "2580")
    phone = station_phone(owner)
    assert post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 200
    return phone


def is_not_found_page(r):
    return r.status_code == 404 and NOT_FOUND in r.text


# ---- the landing page ----------------------------------------------------------------------------------------

def test_known_legacy_station_serves_the_page_when_auth_is_off():
    r = TestClient(app).get("/s/oven-line")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert 'id="mic"' in r.text and r.headers["cache-control"] == "no-store"


def test_unknown_station_gets_the_friendly_404_page():
    assert is_not_found_page(TestClient(app).get("/s/no-such-line"))


@pytest.mark.parametrize("bad", ["Bad_Id", "-start", "a" * 65, "a.b", "%3Cscript%3E", "a%20b"])
def test_malformed_ids_get_the_friendly_404_page(bad):
    assert is_not_found_page(TestClient(app).get(f"/s/{bad}"))


def test_nobody_signed_in_is_sent_to_the_picker_when_auth_is_required(auth_on):
    r = new_client().get("/s/s1", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/worker?next=%2Fs%2Fs1"
    # nothing is revealed about whether the station exists
    r = new_client().get("/s/no-such-line", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/worker?next=%2Fs%2Fno-such-line"


def test_shared_phone_with_no_worker_is_sent_to_the_picker(auth_on):
    owner = owner_with_station()
    r = station_phone(owner).get("/s/s1", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].startswith("/worker?next=")


def test_signed_in_worker_gets_the_page(auth_on):
    owner = owner_with_station()
    worker = signed_in_worker(owner)
    r = worker.get("/s/s1")
    assert r.status_code == 200 and 'id="mic"' in r.text
    assert owner.get("/s/s1").status_code == 200
    assert is_not_found_page(worker.get("/s/missing"))


def test_a_worker_of_factory_a_opening_factory_bs_station_gets_the_404_page(auth_on):
    owner_a = owner_with_station("Factory A")
    worker_a = signed_in_worker(owner_a)
    owner_b, _, _ = signup(factory_name="Factory B")
    assert post(owner_b, "/api/stations", {**STATION, "id": "only-b"}).status_code == 201
    assert worker_a.get("/s/s1").status_code == 200
    assert is_not_found_page(worker_a.get("/s/only-b"))
    assert is_not_found_page(owner_a.get("/s/only-b"))
    assert is_not_found_page(owner_b.get("/s/s1"))


def test_the_page_loads_auth_js_and_has_no_inline_scripts():
    for path in ("/s/oven-line", "/s/no-such-line"):
        html = TestClient(app).get(path).text
        scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", html, flags=re.S | re.I)
        if path == "/s/oven-line":  # the 404 page is static and loads no scripts at all
            assert any('src="/shared/auth.js"' in attrs for attrs, _ in scripts), path
        assert all("src=" in attrs and not body.strip() for attrs, body in scripts), path
        assert not re.search(r"\son[a-z]+\s*=", html, flags=re.I), path


def test_the_pages_own_files_and_the_vendored_scanner_are_served():
    c = TestClient(app)
    for path in ("/worker-ui/state.js", "/worker-ui/worker.js", "/worker-ui/worker.css", "/vendor/jsqr.js"):
        assert c.get(path).status_code == 200, path
    assert "javascript" in c.get("/vendor/jsqr.js").headers["content-type"]


# ---- today's count -------------------------------------------------------------------------------------------

def test_today_counts_entries_made_today_and_is_per_station(auth_on):
    owner = owner_with_station()
    worker = signed_in_worker(owner)
    assert worker.get("/api/worker/today", params={"station": "s1"}).json()["count"] == 0
    assert post(worker, "/api/entries", ENTRY).status_code == 201
    assert post(worker, "/api/entries", {**ENTRY, "values": {**ENTRY["values"], "batch_no": 8}}).status_code == 201
    body = worker.get("/api/worker/today", params={"station": "s1"}).json()
    assert body["count"] == 2 and body["station_id"] == "s1" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", body["date"])
    assert worker.get("/api/worker/today", params={"station": "missing"}).status_code == 404


def test_today_ignores_entries_from_other_days(auth_on, monkeypatch):
    from datetime import timedelta
    from server.store import db
    owner = owner_with_station()
    worker = signed_in_worker(owner)
    assert post(worker, "/api/entries", ENTRY).status_code == 201
    real_now = db.now
    monkeypatch.setattr(db, "now", lambda: real_now() + timedelta(days=2))
    assert worker.get("/api/worker/today", params={"station": "s1"}).json()["count"] == 0


def test_today_adds_legacy_rows_for_legacy_stations_only():
    c = TestClient(app)
    before = c.get("/api/worker/today", params={"station": "oven-line"}).json()["count"]
    r = c.post("/api/rows", json={"station_id": "oven-line", "batch_no": 9, "machine": "Oven 1",
                                  "temperature_c": 180, "rejects": 1, "transcript": "Manual entry", "source": "manual"})
    assert r.status_code == 201
    assert c.get("/api/worker/today", params={"station": "oven-line"}).json()["count"] == before + 1


def test_today_refuses_anonymous_callers_and_stations_of_other_factories(auth_on):
    owner_a = owner_with_station("Factory A")
    worker_a = signed_in_worker(owner_a)
    assert post(worker_a, "/api/entries", ENTRY).status_code == 201
    assert new_client().get("/api/worker/today", params={"station": "s1"}).status_code == 401
    assert station_phone(owner_a).get("/api/worker/today", params={"station": "s1"}).status_code == 403
    owner_b, _, _ = signup(factory_name="Factory B")
    assert owner_b.get("/api/worker/today", params={"station": "s1"}).status_code == 404


# ---- the prompt list -----------------------------------------------------------------------------------------

def test_prompts_lists_only_the_files_present(monkeypatch, tmp_path):
    web = tmp_path / "web"
    audio = web / "worker" / "audio"
    audio.mkdir(parents=True)
    monkeypatch.setattr(config, "WEB_DIR", web)
    c = TestClient(app)
    assert c.get("/api/worker/prompts").json() == {"available": []}
    (audio / "boliye.wav").write_bytes(b"RIFF")
    (audio / "photo_lijiye.wav").write_bytes(b"RIFF")
    (audio / "not_a_prompt.wav").write_bytes(b"RIFF")
    (audio / "save_ho_gaya.txt").write_bytes(b"x")
    assert c.get("/api/worker/prompts").json() == {"available": ["boliye", "photo_lijiye"]}


def test_prompts_refuse_anonymous_callers(auth_on):
    assert new_client().get("/api/worker/prompts").status_code == 401


def test_prompt_maker_covers_exactly_the_prompts_the_server_lists():
    """tools/make_prompts.py is never run in tests (it needs Gemini); this only checks its keys and output folder."""
    import importlib.util
    from pathlib import Path
    from server.worker.routes import PROMPT_KEYS

    path = Path(config.WEB_DIR).parent / "tools" / "make_prompts.py"
    spec = importlib.util.spec_from_file_location("make_prompts", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert tuple(module.PROMPTS) == PROMPT_KEYS
    assert module.DEFAULT_OUT == Path(config.WEB_DIR) / "worker" / "audio"


# ---- sign-in tells the page which kind of factory it is (so it can pick the right landing page) -----------------

def test_worker_login_reply_names_the_factory(auth_on):
    owner = owner_with_station()
    wid = add_worker(owner, "Ravi", "2580")
    phone = station_phone(owner)
    body = post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).json()
    assert body["factory"]["demo"] is False and body["factory"]["name"] == "Acme"


# ---- the built-in production register is hidden from a real factory's pickers -------------------------------------

def test_real_factory_does_not_list_the_builtin_production_register_twice(auth_on):
    owner = owner_with_station()
    assert post(owner, "/api/registers/from-template", {"template_id": "production"}).status_code == 201
    ids = [r["id"] for r in owner.get("/api/registers").json()["registers"]]
    assert "production" not in ids and "production_log" in ids
    # a station that already uses it keeps working
    assert owner.get("/api/stations/s1").json()["register"]["id"] == "production"


def test_demo_factory_still_lists_the_builtin_production_register():
    ids = [r["id"] for r in TestClient(app).get("/api/registers").json()["registers"]]
    assert "production" in ids
