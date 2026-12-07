"""Factories, people and sign-in: roles, lockout, cookie tampering, cross-factory denial, CSRF, demo separation."""
import re
import uuid

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from server.auth import passwords, settings, tokens
from server.auth.deps import require_role
from server.main import app
from server.store import accounts

PASSWORD = "correct horse 7"


@pytest.fixture(autouse=True)
def fast_scrypt(monkeypatch):
    monkeypatch.setattr(passwords, "N", 2 ** 10)
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "test-secret-" + "x" * 40)
    monkeypatch.delenv("GAWAH_AUTH_REQUIRED", raising=False)
    with accounts.connect() as c:  # attempt counters from earlier tests must not lock this one out
        c.run("DELETE FROM throttle")


def new_client() -> TestClient:
    return TestClient(app, base_url="http://testserver")


def csrf_of(client: TestClient) -> str:
    return client.get("/api/auth/me").json()["csrf"]


def post(client, url, body=None, csrf=None, **kw):
    """Uses the token this client last saw; a stale one (after sign-in the token changes) is fetched again once."""
    explicit = csrf is not None
    for attempt in range(2):
        token = csrf if explicit else (getattr(client, "_csrf", None) or csrf_of(client))
        client._csrf = token
        r = client.post(url, json=body if body is not None else {}, headers={"X-CSRF-Token": token}, **kw)
        if explicit or r.status_code != 403 or r.json().get("error") != "csrf" or attempt:
            if r.status_code < 300 and isinstance(r.json(), dict) and r.json().get("csrf"):
                client._csrf = r.json()["csrf"]
            return r
        client._csrf = csrf_of(client)
    return r


def email() -> str:
    return f"owner-{uuid.uuid4().hex[:8]}@example.com"


def signup(client=None, **over):
    client = client or new_client()
    body = {"factory_name": "Shree Plastics", "name": "Asha", "email": email(), "password": PASSWORD, **over}
    r = post(client, "/api/auth/signup", body)
    assert r.status_code == 201, r.text
    return client, body, r.json()


def add_worker(client, name="Ravi", pin="2580"):
    r = post(client, "/api/users", {"role": "worker", "name": name, "pin": pin}, csrf=client.get("/api/auth/me").json()["csrf"])
    assert r.status_code == 201, r.text
    return r.json()["user"]["id"]


def station_phone(owner_client) -> TestClient:
    """A second browser the owner turns into a shared station phone, with no one signed in."""
    session = owner_client.cookies.get(settings.SESSION_COOKIE)
    r = post(owner_client, "/api/auth/device", {"label": "Line 1"})
    assert r.status_code == 201
    phone = new_client()
    phone.cookies.set(settings.DEVICE_COOKIE, owner_client.cookies.get(settings.DEVICE_COOKIE))
    # Making a station signs the owner out of that phone; the tests keep using the owner on "another" device.
    owner_client.cookies.clear()
    owner_client.cookies.set(settings.SESSION_COOKIE, session)
    return phone


# ---- hashing -------------------------------------------------------------------------------------------------

def test_hash_is_scrypt_salted_and_verifies():
    a, b = passwords.hash_secret("hunter22!"), passwords.hash_secret("hunter22!")
    assert a != b and a.startswith("scrypt$")
    assert passwords.verify_secret("hunter22!", a) and not passwords.verify_secret("hunter23!", a)
    assert "hunter22" not in a


@pytest.mark.parametrize("stored", [None, "", "plain", "scrypt$1$2", "md5$1$1$1$a$b", "scrypt$99999999$8$1$AAAA$AAAA"])
def test_malformed_hash_is_just_false(stored):
    assert passwords.verify_secret("x", stored) is False


@pytest.mark.parametrize("pin,ok", [("2580", True), ("0000", False), ("1234", False), ("4321", False), ("12", False),
                                    ("12345", False), ("abcd", False), ("", False)])
def test_pin_rules(pin, ok):
    assert (passwords.pin_problem(pin) is None) is ok


# ---- sign-up and sign-in -------------------------------------------------------------------------------------

def test_signup_creates_owner_session_with_safe_cookie_flags():
    client, body, data = signup()
    assert data["user"]["role"] == "owner" and data["factory"]["demo"] is False
    header = client.post("/api/auth/login", json={"email": body["email"], "password": PASSWORD},
                         headers={"X-CSRF-Token": csrf_of(client)}).headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header
    me = client.get("/api/auth/me").json()
    assert me["authenticated"] and me["role"] == "owner" and me["factory"]["name"] == "Shree Plastics"


def test_signup_validation_and_duplicate_email():
    c = new_client()
    assert post(c, "/api/auth/signup", {"factory_name": "F", "name": "A", "email": "nope", "password": PASSWORD}).status_code == 422
    assert post(c, "/api/auth/signup", {"factory_name": "F", "name": "A", "email": email(), "password": "short"}).status_code == 422
    assert post(c, "/api/auth/signup", {"factory_name": "", "name": "A", "email": email(), "password": PASSWORD}).status_code == 422
    _, body, _ = signup()
    again = post(new_client(), "/api/auth/signup", {"factory_name": "G", "name": "B", "email": body["email"].upper(), "password": PASSWORD})
    assert again.status_code == 409 and again.json()["error"] == "email_taken"


def test_login_errors_do_not_reveal_whether_the_email_exists():
    _, body, _ = signup()
    c = new_client()
    wrong_pw = post(c, "/api/auth/login", {"email": body["email"], "password": "not the password"})
    no_user = post(c, "/api/auth/login", {"email": "nobody@example.com", "password": "not the password"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()


def test_login_locks_after_five_wrong_passwords_even_for_unknown_emails():
    _, body, _ = signup()
    c = new_client()
    for _ in range(5):
        assert post(c, "/api/auth/login", {"email": body["email"], "password": "wrong-password"}).status_code == 401
    assert post(c, "/api/auth/login", {"email": body["email"], "password": PASSWORD}).status_code == 429  # right one refused too
    ghost = "ghost-%s@example.com" % uuid.uuid4().hex[:6]
    for _ in range(5):
        post(c, "/api/auth/login", {"email": ghost, "password": "wrong-password"})
    assert post(c, "/api/auth/login", {"email": ghost, "password": "wrong-password"}).status_code == 429  # same as a real one


def test_logout_clears_the_session():
    client, _, _ = signup()
    assert post(client, "/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").json()["authenticated"] is False


def test_signup_can_be_closed(monkeypatch):
    monkeypatch.setenv("GAWAH_SIGNUP_OPEN", "0")
    r = post(new_client(), "/api/auth/signup", {"factory_name": "F", "name": "A", "email": email(), "password": PASSWORD})
    assert r.status_code == 403 and r.json()["error"] == "signup_closed"


# ---- CSRF ----------------------------------------------------------------------------------------------------

def test_state_changing_requests_need_the_csrf_token():
    c = new_client()
    body = {"factory_name": "F", "name": "A", "email": email(), "password": PASSWORD}
    assert c.post("/api/auth/signup", json=body).status_code == 403                                  # none
    assert c.post("/api/auth/signup", json=body, headers={"X-CSRF-Token": "guess"}).status_code == 403  # wrong
    token = csrf_of(c)
    other = new_client()
    assert other.post("/api/auth/signup", json=body, headers={"X-CSRF-Token": token}).status_code == 403  # someone else's
    assert c.post("/api/auth/signup", json=body, headers={"X-CSRF-Token": token}).status_code == 201


def test_cross_site_origin_is_refused_even_with_a_token():
    client, _, _ = signup()
    r = client.post("/api/users", json={"role": "worker", "name": "X", "pin": "2580"},
                    headers={"X-CSRF-Token": csrf_of(client), "Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"] == "csrf"
    ok = client.post("/api/users", json={"role": "worker", "name": "X", "pin": "2580"},
                     headers={"X-CSRF-Token": csrf_of(client), "Origin": "http://testserver"})
    assert ok.status_code == 201


def test_session_token_is_not_the_csrf_cookie_of_another_browser():
    a, _, _ = signup()
    b, _, _ = signup()
    r = b.post("/api/users", json={"role": "worker", "name": "X", "pin": "2580"}, headers={"X-CSRF-Token": csrf_of(a)})
    assert r.status_code == 403


# ---- cookies -------------------------------------------------------------------------------------------------

def test_tampered_or_foreign_cookies_are_ignored():
    client, _, _ = signup()
    good = client.cookies.get(settings.SESSION_COOKIE)
    body, mac = good.split(".")
    for bad in (body + "." + mac[:-2] + "AA", "A" + body[1:] + "." + mac, body, "", "x.y.z", body + "." + mac + "."):
        c = new_client()
        c.cookies.set(settings.SESSION_COOKIE, bad)
        assert c.get("/api/auth/me").json()["authenticated"] is False, bad
    # A device cookie cannot be passed off as a session cookie, nor signed with another secret.
    forged = tokens.sign("session", {"uid": "u_x", "fid": "f_x", "sv": 1, "csrf": "c"}, 60)
    c = new_client()
    c.cookies.set(settings.SESSION_COOKIE, forged)
    assert c.get("/api/auth/me").json()["authenticated"] is False


def test_cookie_signed_with_another_secret_or_expired_is_refused(monkeypatch):
    client, _, data = signup()
    uid, fid = data["user"]["id"], data["factory"]["id"]
    user = accounts.get_user(uid)
    make = lambda ttl: tokens.sign("session", {"uid": uid, "fid": fid, "sv": user["session_version"], "csrf": "c"}, ttl)
    c = new_client()
    c.cookies.set(settings.SESSION_COOKIE, make(60))
    assert c.get("/api/auth/me").json()["authenticated"] is True
    c2 = new_client()
    c2.cookies.set(settings.SESSION_COOKIE, make(-5))
    assert c2.get("/api/auth/me").json()["authenticated"] is False
    token = make(60)
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "a-different-secret-" + "y" * 30)
    c3 = new_client()
    c3.cookies.set(settings.SESSION_COOKIE, token)
    assert c3.get("/api/auth/me").json()["authenticated"] is False


def test_cookie_for_the_wrong_factory_does_not_work():
    _, _, a = signup()
    _, _, b = signup()
    user = accounts.get_user(a["user"]["id"])
    c = new_client()
    c.cookies.set(settings.SESSION_COOKIE, tokens.sign(
        "session", {"uid": user["id"], "fid": b["factory"]["id"], "sv": user["session_version"], "csrf": "c"}, 60))
    assert c.get("/api/auth/me").json()["authenticated"] is False


def test_deactivating_a_person_ends_their_session():
    owner, _, _ = signup()
    wid = add_worker(owner)
    phone = station_phone(owner)
    assert post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 200
    assert phone.get("/api/auth/me").json()["role"] == "worker"
    assert post(owner, f"/api/users/{wid}/active", {"active": False}).status_code == 200
    assert phone.get("/api/auth/me").json()["role"] == "device"  # back to the picker


def test_signed_cookie_helpers_round_trip():
    t = tokens.sign("session", {"a": 1}, 30)
    assert tokens.verify("session", t)["a"] == 1
    assert tokens.verify("device", t) is None  # kind is part of what is signed
    assert tokens.verify("session", t, now=10 ** 11) is None  # expired


# ---- workers, PINs, shared phone ----------------------------------------------------------------------------

def test_worker_picker_flow():
    owner, _, _ = signup()
    wid = add_worker(owner, "Ravi")
    add_worker(owner, "Sita", "1357")
    phone = station_phone(owner)
    assert phone.get("/api/auth/me").json()["role"] == "device"
    names = phone.get("/api/auth/workers").json()["workers"]
    assert sorted(w["name"] for w in names) == ["Ravi", "Sita"] and all(set(w) == {"id", "name"} for w in names)
    r = post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "worker"
    assert "pin" not in r.text and "hash" not in r.text
    assert phone.get("/api/auth/me").json()["role"] == "worker"
    post(phone, "/api/auth/logout")
    assert phone.get("/api/auth/me").json()["role"] == "device"  # the phone stays a station


def test_pin_locks_after_five_wrong_tries_and_supervisor_can_unlock():
    owner, _, _ = signup()
    wid = add_worker(owner)
    phone = station_phone(owner)
    for i in range(4):
        r = post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "9999"})
        assert r.status_code == 401 and r.json()["attempts_left"] == 4 - i
    last = post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "9999"})
    assert last.status_code == 423 and last.json()["error"] == "locked"
    assert post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 423  # even the right PIN
    listed = {u["id"]: u for u in owner.get("/api/users").json()["users"]}
    assert listed[wid]["locked_seconds"] > 0
    assert post(owner, f"/api/users/{wid}/unlock").status_code == 200
    assert post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 200


def test_pin_lock_expires_after_the_lock_time():
    owner, _, _ = signup()
    wid = add_worker(owner)
    key = "pin:" + wid
    for _ in range(5):
        accounts.record_failure(key, limit=5, window=900, lock=900, now=1000)
    assert accounts.locked_for(key, now=1001) > 0
    assert accounts.locked_for(key, now=1000 + 901) == 0
    assert accounts.record_failure(key, limit=5, window=900, lock=900, now=3000) == 4  # a fresh count


def test_failures_outside_the_window_do_not_add_up():
    key = "t:" + uuid.uuid4().hex
    for t in (0, 1000, 2000, 3000, 4000, 5000):
        accounts.record_failure(key, limit=5, window=900, lock=900, now=t)
    assert accounts.locked_for(key, now=5001) == 0


def test_wrong_name_and_wrong_pin_look_the_same():
    owner, _, _ = signup()
    wid = add_worker(owner)
    phone = station_phone(owner)
    unknown = post(phone, "/api/auth/worker-login", {"worker_id": "u_doesnotexist", "pin": "2580"})
    wrong = post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "9999"})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json()["error"] == wrong.json()["error"] == "bad_pin"


def test_guessing_across_workers_trips_the_phone_limit(monkeypatch):
    owner, _, _ = signup()
    ids = [add_worker(owner, f"W{i}", "2580") for i in range(8)]
    phone = station_phone(owner)
    codes = []
    for n in range(30):
        codes.append(post(phone, "/api/auth/worker-login", {"worker_id": ids[n % 8], "pin": "9999"}).status_code)
    assert 429 in codes  # one phone cannot spray PINs over every name


def test_worker_pin_is_hashed_in_the_database():
    owner, _, _ = signup()
    wid = add_worker(owner, "Ravi", "2580")
    row = accounts.get_user(wid)
    assert row["pin_hash"].startswith("scrypt$") and "2580" not in row["pin_hash"] and row["password_hash"] is None


def test_worker_names_must_be_unique_and_pins_not_trivial():
    owner, _, _ = signup()
    add_worker(owner, "Ravi")
    dup = post(owner, "/api/users", {"role": "worker", "name": "ravi", "pin": "2580"})
    assert dup.status_code == 409 and dup.json()["error"] == "name_taken"
    weak = post(owner, "/api/users", {"role": "worker", "name": "Meena", "pin": "1234"})
    assert weak.status_code == 422 and weak.json()["error"] == "weak_pin"


def test_reset_pin_replaces_it_and_clears_the_lock():
    owner, _, _ = signup()
    wid = add_worker(owner)
    phone = station_phone(owner)
    for _ in range(5):
        post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "9999"})
    assert post(owner, f"/api/users/{wid}/pin", {"pin": "7391"}).status_code == 200
    assert post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 401
    assert post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "7391"}).status_code == 200


def test_a_revoked_station_phone_stops_working():
    owner, _, _ = signup()
    add_worker(owner)
    phone = station_phone(owner)
    assert phone.get("/api/auth/workers").status_code == 200
    device_id = owner.get("/api/devices").json()["devices"][0]["id"]
    assert post(owner, f"/api/devices/{device_id}/revoke").status_code == 200
    assert phone.get("/api/auth/me").json()["role"] == "demo"  # flag off: nobody signed in acts as the demo factory
    assert phone.get("/api/auth/workers").json() == {"workers": []}


def test_making_a_station_phone_does_not_hand_out_a_new_token():
    owner, _, _ = signup()
    before = csrf_of(owner)
    r = owner.post("/api/auth/device", json={"label": "Line 1"}, headers={"X-CSRF-Token": before})
    assert r.status_code == 201 and "csrf" not in r.json()
    assert owner.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_of(owner)}).status_code == 200


# ---- roles ---------------------------------------------------------------------------------------------------

def test_supervisor_can_add_workers_but_not_supervisors():
    owner, _, _ = signup()
    sup_mail = email()
    r = post(owner, "/api/users", {"role": "supervisor", "name": "Kiran", "email": sup_mail, "password": PASSWORD})
    assert r.status_code == 201
    sup = new_client()
    assert post(sup, "/api/auth/login", {"email": sup_mail, "password": PASSWORD}).status_code == 200
    assert sup.get("/api/auth/me").json()["role"] == "supervisor"
    assert post(sup, "/api/users", {"role": "worker", "name": "Dev", "pin": "2580"}).status_code == 201
    no = post(sup, "/api/users", {"role": "supervisor", "name": "Z", "email": email(), "password": PASSWORD})
    assert no.status_code == 403
    assert post(sup, "/api/users", {"role": "owner", "name": "Z", "email": email(), "password": PASSWORD}).status_code == 422


def test_a_supervisor_cannot_manage_other_supervisors_or_the_owner():
    owner, _, data = signup()
    sup_mail, other_mail = email(), email()
    sid = post(owner, "/api/users", {"role": "supervisor", "name": "K", "email": sup_mail, "password": PASSWORD}).json()["user"]["id"]
    oid = post(owner, "/api/users", {"role": "supervisor", "name": "L", "email": other_mail, "password": PASSWORD}).json()["user"]["id"]
    sup = new_client()
    post(sup, "/api/auth/login", {"email": sup_mail, "password": PASSWORD})
    assert post(sup, f"/api/users/{oid}/active", {"active": False}).status_code == 404
    assert post(sup, f"/api/users/{data['user']['id']}/active", {"active": False}).status_code == 404
    assert post(owner, f"/api/users/{data['user']['id']}/active", {"active": False}).status_code == 404  # the owner is never switched off


def test_workers_and_stations_cannot_manage_people():
    owner, _, _ = signup()
    wid = add_worker(owner)
    phone = station_phone(owner)
    assert post(phone, "/api/users", {"role": "worker", "name": "N", "pin": "2580"}).status_code == 403
    post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"})
    assert post(phone, "/api/users", {"role": "worker", "name": "N", "pin": "2580"}).status_code == 403
    assert phone.get("/api/users").status_code == 403
    assert post(phone, "/api/auth/device", {"label": "mine"}).status_code == 403


def test_people_routes_need_sign_in_when_required(monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    c = new_client()
    assert c.get("/api/users").status_code == 401
    assert post(c, "/api/users", {"role": "worker", "name": "N", "pin": "2580"}).status_code == 401


# ---- factories are separate ----------------------------------------------------------------------------------

def test_cross_factory_access_is_denied():
    a, _, _ = signup(factory_name="Factory A")
    b, _, _ = signup(factory_name="Factory B")
    a_worker = add_worker(a, "Alok")
    b_worker = add_worker(b, "Bela")
    assert [u["name"] for u in b.get("/api/users").json()["users"] if u["role"] == "worker"] == ["Bela"]
    for url, body in ((f"/api/users/{a_worker}/active", {"active": False}), (f"/api/users/{a_worker}/pin", {"pin": "7391"}),
                      (f"/api/users/{a_worker}/unlock", {})):
        assert post(b, url, body).status_code == 404
    assert accounts.get_user(a_worker)["active"] == 1
    # B's station phone cannot sign A's worker in, nor see A's names
    phone_b = station_phone(b)
    assert [w["name"] for w in phone_b.get("/api/auth/workers").json()["workers"]] == ["Bela"]
    r = post(phone_b, "/api/auth/worker-login", {"worker_id": a_worker, "pin": "2580"})
    assert r.status_code == 401 and r.json()["error"] == "bad_pin"
    assert post(phone_b, "/api/auth/worker-login", {"worker_id": b_worker, "pin": "2580"}).status_code == 200
    # nor can B revoke A's phone
    station_phone(a)
    a_device = a.get("/api/devices").json()["devices"][0]["id"]
    assert post(b, f"/api/devices/{a_device}/revoke").status_code == 404


def test_request_state_carries_the_factory_user_and_role():
    probe = FastAPI()

    @probe.get("/whoami")
    def whoami(request: __import__("fastapi").Request):
        s = request.state
        return {"factory_id": s.factory_id, "user_id": s.user_id, "role": s.role}

    @probe.get("/owner-only")
    def owner_only(role=Depends(require_role("owner", "supervisor"))):
        return {"role": role}

    from server import auth
    probe.add_middleware(auth.AuthMiddleware)
    probe.add_exception_handler(auth.AuthError, auth.auth_error_handler)
    owner, _, data = signup()
    cookies = dict(owner.cookies)
    c = TestClient(probe)
    c.cookies.update(cookies)
    assert c.get("/whoami").json() == {"factory_id": data["factory"]["id"], "user_id": data["user"]["id"], "role": "owner"}
    assert c.get("/owner-only").json() == {"role": "owner"}
    assert TestClient(probe).get("/whoami").json() == {"factory_id": "default", "user_id": None, "role": "demo"}


# ---- the flag and the demo factory ---------------------------------------------------------------------------

def test_flag_off_anonymous_acts_as_the_demo_factory_and_passes_role_checks():
    probe = FastAPI()
    from server import auth
    probe.add_middleware(auth.AuthMiddleware)
    probe.add_exception_handler(auth.AuthError, auth.auth_error_handler)

    @probe.get("/who")
    def who(request: __import__("fastapi").Request):
        return {"factory_id": request.state.factory_id, "role": request.state.role}

    @probe.post("/write")
    def write(role=Depends(require_role("worker", "supervisor", "owner"))):
        return {"role": role}

    c = TestClient(probe)
    assert c.get("/who").json() == {"factory_id": "default", "role": "demo"}
    assert c.post("/write").json() == {"role": "demo"}


def test_flag_on_blocks_anonymous_but_keeps_demo_scope(monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    probe = FastAPI()
    from server import auth
    probe.add_middleware(auth.AuthMiddleware)
    probe.add_exception_handler(auth.AuthError, auth.auth_error_handler)

    @probe.get("/api/data")
    def data(role=Depends(require_role("worker", "supervisor", "owner"))):
        return {"role": role}

    c = TestClient(probe)
    r = c.get("/api/data")
    assert r.status_code == 401 and r.json()["error"] == "auth_required"
    assert c.get("/api/data", headers={"X-Gawah-Demo": "1"}).json() == {"role": "demo"}
    monkeypatch.setenv("GAWAH_DEMO_PUBLIC", "0")
    assert c.get("/api/data", headers={"X-Gawah-Demo": "1"}).status_code == 401


def test_a_signed_in_owner_still_sees_only_demo_data_on_demo_requests():
    probe = FastAPI()
    from server import auth
    probe.add_middleware(auth.AuthMiddleware)

    @probe.get("/api/demo/x")
    def demo_x(request: __import__("fastapi").Request):
        return {"factory_id": request.state.factory_id, "user_id": request.state.user_id, "role": request.state.role}

    @probe.get("/api/rows")
    def rows(request: __import__("fastapi").Request):
        return {"factory_id": request.state.factory_id}

    owner, _, data = signup()
    c = TestClient(probe)
    c.cookies.update(dict(owner.cookies))
    assert c.get("/api/demo/x").json() == {"factory_id": "default", "user_id": None, "role": "demo"}
    assert c.get("/api/rows", headers={"X-Gawah-Demo": "1"}).json() == {"factory_id": "default"}
    assert c.get("/api/rows").json() == {"factory_id": data["factory"]["id"]}


def test_demo_factory_exists_flagged_and_real_factories_are_not():
    _, _, data = signup()
    assert accounts.get_factory("default")["demo"] == 1
    assert accounts.get_factory(data["factory"]["id"])["demo"] == 0
    assert new_client().get("/api/auth/me").json()["factory"]["demo"] is True


def test_nobody_can_be_added_to_the_demo_factory():
    owner, _, data = signup()
    user = accounts.get_user(data["user"]["id"])
    c = new_client()
    c.cookies.set(settings.SESSION_COOKIE, tokens.sign(
        "session", {"uid": user["id"], "fid": "default", "sv": user["session_version"], "csrf": "c"}, 60))
    assert c.get("/api/auth/me").json()["authenticated"] is False  # a session cannot point at another factory


# ---- the hackathon app is unchanged -------------------------------------------------------------------------

def test_existing_pages_and_api_still_work_with_no_cookies():
    c = new_client()
    assert c.get("/api/rows").status_code == 200
    assert c.get("/operator").status_code == 200
    for page in ("/signin", "/signup", "/team", "/worker"):
        r = c.get(page)
        assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    for asset in ("accounts.css", "accounts.js", "signin.js", "signup.js", "team.js", "worker.js"):
        assert c.get(f"/accounts/{asset}").status_code == 200


def test_pages_have_no_inline_scripts_or_innerhtml():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "web" / "accounts"
    for f in root.iterdir():
        text = f.read_text(encoding="utf-8")
        assert "innerHTML" not in text, f.name
        if f.suffix == ".html":
            assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>\s*\S", text), f.name
            assert " style=" not in text, f.name


def test_session_secret_falls_back_to_a_random_one_with_a_warning(monkeypatch, caplog):
    monkeypatch.delenv("GAWAH_SESSION_SECRET")
    monkeypatch.setattr(settings, "_fallback_secret", None)
    with caplog.at_level("WARNING", logger="gawah.auth"):
        first = settings.session_secret()
    assert len(first) >= 32 and "GAWAH_SESSION_SECRET" in caplog.text
    assert settings.session_secret() == first


def test_making_a_station_phone_signs_the_owner_out_of_that_phone():
    owner, _, _ = signup()
    assert owner.get("/api/auth/me").json()["role"] == "owner"
    r = post(owner, "/api/auth/device", {"label": "Line 1"})
    assert r.status_code == 201
    me = owner.get("/api/auth/me").json()
    assert me["role"] in ("device", "demo", "anonymous") and me["user"] is None  # not the owner any more
    assert owner.get("/api/users").status_code in (401, 403) or owner.get("/api/users").json() == {"users": []}
    assert owner.cookies.get(settings.DEVICE_COOKIE)  # the phone is still a station
    assert owner.get("/api/auth/workers").status_code == 200


@pytest.mark.parametrize("bad_secret", [None, "", "   ", "too-short-31-chars-123456789012"])
def test_auth_required_refuses_startup_without_32_char_secret(monkeypatch, caplog, bad_secret):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    if bad_secret is None:
        monkeypatch.delenv("GAWAH_SESSION_SECRET", raising=False)
    else:
        monkeypatch.setenv("GAWAH_SESSION_SECRET", bad_secret)
    monkeypatch.setattr(settings, "_fallback_secret", None)
    with caplog.at_level("ERROR", logger="gawah.auth"):
        with pytest.raises(RuntimeError, match="GAWAH_SESSION_SECRET"):
            with TestClient(app):
                pass
    assert "GAWAH_SESSION_SECRET" in caplog.text


def test_demo_mode_starts_with_random_fallback_secret(monkeypatch, caplog):
    monkeypatch.delenv("GAWAH_AUTH_REQUIRED", raising=False)
    monkeypatch.delenv("GAWAH_SESSION_SECRET", raising=False)
    monkeypatch.setattr(settings, "_fallback_secret", None)
    with caplog.at_level("WARNING", logger="gawah.auth"):
        with TestClient(app) as client:
            assert client.get("/api/health").status_code == 200
    assert "GAWAH_SESSION_SECRET" in caplog.text


def test_auth_required_starts_with_32_char_secret(monkeypatch):
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "s" * 32)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
