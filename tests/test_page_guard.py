"""Owner pages are not handed to strangers: signed-out visitors go to /signin, workers get 403, demo mode is unchanged."""
import pytest

from server.api import limits
from server.auth import passwords
from tests.test_accounts import PASSWORD, add_worker, email, new_client, post, signup, station_phone

PAGES = ("/studio", "/setup", "/setup/qr", "/owner", "/accuracy")


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(passwords, "N", 2 ** 10)
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "page-secret-" + "x" * 40)
    monkeypatch.setenv("GAWAH_DEMO_PUBLIC", "0")
    monkeypatch.setattr(limits, "writes", limits.WriteLimiter())
    monkeypatch.setattr(limits, "signed_writes", limits.SignedWriteLimiter())


def test_signed_out_visitor_is_sent_to_signin(monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    anon = new_client()
    for path in PAGES:
        r = anon.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/signin", path


def test_signed_in_worker_gets_403(monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    owner, _, _ = signup()
    wid = add_worker(owner, "Ravi", "2580")
    worker = station_phone(owner)
    assert post(worker, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 200
    for path in PAGES:
        r = worker.get(path, follow_redirects=False)
        assert r.status_code == 403 and r.json()["error"] == "forbidden", path


def test_owner_and_supervisor_get_the_pages(monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    owner, _, _ = signup()
    mail = email()
    assert post(owner, "/api/users", {"role": "supervisor", "name": "Kiran", "email": mail,
                                      "password": PASSWORD}).status_code == 201
    sup = new_client()
    assert post(sup, "/api/auth/login", {"email": mail, "password": PASSWORD}).status_code == 200
    for who in (owner, sup):
        for path in PAGES:
            assert who.get(path, follow_redirects=False).status_code == 200, path


def test_with_auth_off_the_pages_are_served_to_everyone(monkeypatch):
    monkeypatch.delenv("GAWAH_AUTH_REQUIRED", raising=False)
    for path in PAGES:
        assert new_client().get(path, follow_redirects=False).status_code == 200, path


def test_a_browser_refused_a_page_gets_a_friendly_page_but_the_api_keeps_json(monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    owner, _, _ = signup()
    wid = add_worker(owner, "Ravi", "2580")
    worker = station_phone(owner)
    assert post(worker, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 200
    browser = {"accept": "text/html,application/xhtml+xml"}
    for path in PAGES:
        r = worker.get(path, headers=browser, follow_redirects=False)
        assert r.status_code == 403 and "text/html" in r.headers["content-type"], path
        assert "यह पेज" in r.text and "This page is not for your account" in r.text and 'href="/worker"' in r.text
        assert not r.text.lstrip().startswith("{")
    # a station phone nobody has signed into gets the same page
    phone = station_phone(owner)
    assert phone.get("/owner", headers=browser).status_code == 403
    # data routes stay JSON, even when the caller says it likes HTML
    api = worker.get("/api/users", headers=browser)
    assert api.status_code == 403 and api.json()["error"] == "forbidden"
