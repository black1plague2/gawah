"""Factory pack: preview writes nothing, apply is idempotent, export round-trips, roles and tenancy hold."""
import copy
import json
import re
import uuid

import pytest
from fastapi.testclient import TestClient

from server.auth import passwords
from server.main import app
from server.pack import schema
from server.registers import store
from server.store import accounts
from server.accuracy import consent, phrases

PASSWORD = "correct horse 7"


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(passwords, "N", 2 ** 10)
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "pack-test-secret-" + "x" * 32)
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    monkeypatch.setenv("GAWAH_SIGNUP_OPEN", "1")


def new_client() -> TestClient:
    return TestClient(app, base_url="http://testserver")


def req(client, method, url, body=None, raw=None):
    for attempt in range(2):
        token = getattr(client, "_csrf", None) or client.get("/api/auth/me").json()["csrf"]
        client._csrf = token
        headers = {"X-CSRF-Token": token}
        if raw is not None:
            resp = client.request(method, url, content=raw, headers={**headers, "Content-Type": "application/json"})
        else:
            resp = client.request(method, url, json=body, headers=headers)
        if resp.status_code != 403 or resp.json().get("error") != "csrf" or attempt:
            if resp.status_code < 300 and resp.headers.get("content-type", "").startswith("application/json"):
                data = resp.json()
                if isinstance(data, dict) and data.get("csrf"):
                    client._csrf = data["csrf"]
            return resp
        client._csrf = client.get("/api/auth/me").json()["csrf"]
    return resp


def signup(factory_name="Acme Plastics"):
    c = new_client()
    r = req(c, "POST", "/api/auth/signup", {"factory_name": factory_name, "name": "Asha",
                                           "email": f"o-{uuid.uuid4().hex[:8]}@example.com", "password": PASSWORD})
    assert r.status_code == 201, r.text
    return c, r.json()["factory"]["id"]


def pack(**extra):
    base = {
        "pack_version": 1,
        "factory": {"name": "Shree Plastics", "name_hi": "श्री प्लास्टिक्स", "shifts": ["A", "B"]},
        "registers": [{
            "id": "moulding_log", "from_template": "production",
            "name_en": "Moulding log", "name_hi": "मोल्डिंग रजिस्टर",
            "field_overrides": {"temperature_c": {"label_en": "Barrel temp", "label_hi": "बैरल तापमान", "min": 0, "max": 400,
                                                   "add_spoken_aliases": ["barrel"]}},
            "remove_fields": ["quantity"],
            "rule_overrides": {"temp_out_of_limit": {"min": 210, "max": 240, "message_en": "Barrel temp outside 210-240"}},
        }],
        "stations": [{"id": "press-1", "name": "Press 1", "name_hi": "प्रेस 1",
                      "machines": [{"name": "Press 1A"}, {"name": "Press 1B"}], "registers": ["moulding_log"]}],
        "people": [{"role": "worker", "name": "Ramesh"}, {"role": "worker", "name": "Sita"},
                   {"role": "supervisor", "name": "Suresh", "email": "suresh@client.example"}],
        "vocabulary": [{"register": "moulding_log", "field": "machine", "value": "Press 1A", "phrase": "pehla press"},
                       {"register": "moulding_log", "field": "temperature_c", "phrase": "garmi"}],
        "settings": {"retention_days": 14},
    }
    base.update(extra)
    return base


def preview(c, p):
    return req(c, "POST", "/api/factory-pack/preview", p)


def apply(c, p):
    return req(c, "POST", "/api/factory-pack/apply", p)


def snapshot(factory_id):
    regs = {t.id: (t.version, t.model_dump(mode="json")) for t in store.list_registers(factory_id) if t.id != "production"}
    return {"registers": regs, "stations": [s for s in store.list_stations(factory_id)],
            "users": [(u["role"], u["name"]) for u in accounts.list_users(factory_id)],
            "aliases": phrases.list_factory_aliases(factory_id)}


# ---- schema ----

def test_schema_rejects_unknown_keys():
    with pytest.raises(Exception):
        schema.FactoryPack.model_validate({**pack(), "surprise": 1})
    bad = pack()
    bad["registers"][0]["field_overrides"]["temperature_c"]["colour"] = "red"
    c, _ = signup()
    r = preview(c, bad)
    assert r.status_code == 200 and not r.json()["ok"]
    assert r.json()["errors"][0]["path"] == "registers[0].field_overrides.temperature_c.colour"


# ---- preview ----

def test_preview_writes_nothing_and_describes_the_plan():
    c, fid = signup()
    before = snapshot(fid)
    body = preview(c, pack()).json()
    assert body["ok"], body
    assert [r["action"] for r in body["plan"]["registers"]] == ["create"]
    assert [p["action"] for p in body["plan"]["people"]] == ["create"] * 3
    assert snapshot(fid) == before
    assert accounts.get_factory(fid)["name"] == "Acme Plastics"


# ---- apply ----

def test_apply_creates_registers_stations_people_aliases():
    c, fid = signup()
    r = apply(c, pack())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] and len(body["credentials"]) == 3
    tpl = store.get_register(fid, "moulding_log")
    assert tpl.version == 1 and tpl.name_en == "Moulding log"
    assert tpl.field("quantity") is None
    temp = tpl.field("temperature_c")
    assert temp.label_en == "Barrel temp" and temp.label_hi == "बैरल तापमान" and (temp.min, temp.max) == (0, 400)
    assert "barrel" in temp.spoken_aliases
    rule = next(x for x in tpl.rules if x.id == "temp_out_of_limit")
    assert (rule.min, rule.max) == (210, 240) and rule.message_en == "Barrel temp outside 210-240"
    st = store.get_station(fid, "press-1")
    assert st["register_ids"] == ["moulding_log"] and [m["name"] for m in st["machines"]] == ["Press 1A", "Press 1B"]
    users = {(u["role"], u["name"]) for u in accounts.list_users(fid)}
    assert {("worker", "Ramesh"), ("worker", "Sita"), ("supervisor", "Suresh")} <= users
    got = phrases.get_factory_aliases(fid, "moulding_log")
    assert got["choice_aliases"]["machine"]["Press 1A"] == ["pehla press"]
    assert got["field_aliases"]["temperature_c"] == ["garmi"]
    assert accounts.get_factory(fid)["name"] == "Shree Plastics"
    assert consent.get_consent(fid)["retention_days"] == 14


def test_invalid_references_give_json_paths():
    c, fid = signup()
    p = pack()
    p["registers"][0]["field_overrides"]["nope"] = {"min": 1}
    p["registers"][0]["remove_fields"].append("ghost")
    p["registers"][0]["rule_overrides"]["nope_rule"] = {"max": 3}
    p["stations"][0]["registers"] = ["unknown_reg"]
    r = apply(c, p)
    assert r.status_code == 422
    paths = {e["path"] for e in r.json()["errors"]}
    assert {"registers[0].field_overrides.nope", "registers[0].remove_fields[1]", "registers[0].rule_overrides.nope_rule",
            "stations[0].registers[0]"} <= paths
    assert snapshot(fid)["registers"] == {} and store.get_station(fid, "press-1") is None
    q = pack()
    q["registers"][0]["add_rules"] = [{"id": "r1", "field": "missing_field", "op": "above", "max": 3}]
    bad = preview(c, q).json()["errors"]
    assert bad[0]["path"] == "registers[0]" and "missing_field" in bad[0]["message_en"]
    q = pack()
    q["vocabulary"][0]["field"] = "nonexistent"
    q["vocabulary"][1]["value"] = "x"
    errs = {e["path"] for e in preview(c, q).json()["errors"]}
    assert errs == {"vocabulary[0].field", "vocabulary[1].value"}


def test_removing_a_field_a_rule_uses_is_an_error():
    c, _ = signup()
    p = pack()
    p["registers"][0]["remove_fields"] = ["rejects"]
    r = preview(c, p).json()
    assert not r["ok"] and r["errors"][0]["path"] == "registers[0]"


def test_apply_twice_changes_nothing():
    c, fid = signup()
    first = apply(c, pack()).json()
    snap = snapshot(fid)
    second = apply(c, pack())
    assert second.status_code == 200
    body = second.json()
    assert body["credentials"] == []
    assert snapshot(fid) == snap
    assert all(r["action"] == "unchanged" for r in body["plan"]["registers"])
    assert store.get_register(fid, "moulding_log").version == 1
    assert len(first["credentials"]) == 3
    assert not any(l["action"] == "create" for l in body["plan"]["people"])


def test_changed_pack_makes_a_new_register_version_only():
    c, fid = signup()
    apply(c, pack())
    p = pack()
    p["registers"][0]["field_overrides"]["temperature_c"]["max"] = 350
    assert apply(c, p).status_code == 200
    assert store.get_register(fid, "moulding_log").version == 2
    assert len([u for u in accounts.list_users(fid) if u["role"] == "worker"]) == 2


def test_never_deletes():
    c, fid = signup()
    apply(c, pack())
    small = pack(people=[], vocabulary=[], stations=[])
    assert apply(c, small).status_code == 200
    s = snapshot(fid)
    assert store.get_station(fid, "press-1") and len(s["users"]) == 4 and len(s["aliases"]) == 2


# ---- export ----

def test_export_then_apply_into_a_second_factory():
    a, fa = signup("Factory A")
    apply(a, pack())
    exported = req(a, "GET", "/api/factory-pack/export")
    assert exported.status_code == 200 and "attachment" in exported.headers["content-disposition"]
    data = exported.json()
    assert "pin" not in json.dumps(data).lower() and "password" not in json.dumps(data).lower()
    b, fb = signup("Factory B")
    r = apply(b, data)
    assert r.status_code == 200, r.text
    ta, tb = store.get_register(fa, "moulding_log"), store.get_register(fb, "moulding_log")
    assert ta.model_dump(mode="json") == tb.model_dump(mode="json")
    assert store.get_station(fa, "press-1") == store.get_station(fb, "press-1")
    names = lambda f: sorted((u["role"], u["name"]) for u in accounts.list_users(f) if u["role"] == "worker")
    assert names(fa) == names(fb)
    # a supervisor's email belongs to factory A's account, so B skips them with a warning instead of failing
    assert any(w["path"].endswith(".email") for w in r.json()["warnings"])
    assert phrases.get_factory_aliases(fa, "moulding_log") == phrases.get_factory_aliases(fb, "moulding_log")
    # and the export of B can be applied back onto A without a single change
    again = apply(a, req(b, "GET", "/api/factory-pack/export").json()).json()
    assert store.get_register(fa, "moulding_log").version == 1
    assert again["credentials"] == []


# ---- roles and tenancy ----

def _supervisor_and_worker(owner):
    email = f"s-{uuid.uuid4().hex[:6]}@example.com"
    assert req(owner, "POST", "/api/users", {"role": "supervisor", "name": "Kiran", "email": email, "password": PASSWORD}).status_code == 201
    sup = new_client()
    assert req(sup, "POST", "/api/auth/login", {"email": email, "password": PASSWORD}).status_code == 200
    assert req(owner, "POST", "/api/users", {"role": "worker", "name": "Ravi", "pin": "2580"}).status_code == 201
    return sup


def test_supervisor_and_anonymous_are_refused():
    owner, _ = signup()
    sup = _supervisor_and_worker(owner)
    for client in (sup, new_client()):
        for method, url in (("POST", "/api/factory-pack/preview"), ("POST", "/api/factory-pack/apply"), ("GET", "/api/factory-pack/export")):
            r = req(client, method, url, pack() if method == "POST" else None)
            assert r.status_code in (401, 403), (url, r.status_code)
    assert sup.get("/setup/import", headers={"accept": "text/html"}).status_code == 403


def test_worker_gets_403():
    owner, _ = signup()
    wid = req(owner, "POST", "/api/users", {"role": "worker", "name": "Ravi", "pin": "2580"}).json()["user"]["id"]
    session = {n: v for n, v in owner.cookies.items() if "session" in n}
    dev = req(owner, "POST", "/api/auth/device", {"label": "Line phone"})
    assert dev.status_code == 201
    w = new_client()
    for n, v in owner.cookies.items():
        if "device" in n:
            w.cookies.set(n, v)
    for n, v in session.items():
        owner.cookies.set(n, v)
    assert req(w, "POST", "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 200
    assert req(w, "POST", "/api/factory-pack/apply", pack()).status_code == 403
    assert req(w, "GET", "/api/factory-pack/export").status_code == 403
    assert w.get("/setup/import", headers={"accept": "text/html"}).status_code == 403


def test_owner_gets_the_page_and_setup_links_to_it():
    owner, _ = signup()
    page = owner.get("/setup/import", headers={"accept": "text/html"})
    assert page.status_code == 200 and "/setup/import.js" in page.text and "<script>" not in page.text
    assert "/setup/import" in owner.get("/setup", headers={"accept": "text/html"}).text


def test_factory_b_cannot_see_or_touch_factory_a():
    a, fa = signup("A Ltd")
    b, fb = signup("B Ltd")
    apply(a, pack())
    exported = req(b, "GET", "/api/factory-pack/export").json()
    assert exported["registers"] == [] and exported["stations"] == [] and exported["people"] == []
    # a pack naming a register that only A has is an error in B
    p = pack(registers=[], people=[], vocabulary=[])
    r = apply(b, p)
    assert r.status_code == 422
    assert store.get_station(fb, "press-1") is None
    # the pack lands in the caller's own factory even if it names another
    p = pack()
    p["factory"]["name"] = "B Renamed"
    apply(b, p)
    assert accounts.get_factory(fa)["name"] == "Shree Plastics"
    assert accounts.get_factory(fb)["name"] == "B Renamed"
    assert {u["name"] for u in accounts.list_users(fb)} >= {"Ramesh"}


# ---- limits ----

def test_size_limits():
    c, _ = signup()
    big = json.dumps(pack(vocabulary=[{"register": "moulding_log", "field": "machine", "value": "Press 1A", "phrase": "x" * 40}] * 10)) + " " * 1_100_000
    assert req(c, "POST", "/api/factory-pack/preview", raw=big).status_code == 413
    assert req(c, "POST", "/api/factory-pack/preview", raw="not json").status_code == 422
    many = pack(people=[{"role": "worker", "name": f"W{i}"} for i in range(501)])
    r = preview(c, many).json()
    assert not r["ok"] and r["errors"][0]["path"] == "people"
    many = pack(registers=[{"id": f"r{i}", "from_template": "inventory"} for i in range(51)])
    assert not preview(c, many).json()["ok"]
    assert not preview(c, pack(vocabulary=[{"register": "moulding_log", "field": "machine", "value": "Press 1A", "phrase": "p"}] * 2001)).json()["ok"]


# ---- PINs ----

def test_pins_are_never_weak_and_never_stored_or_exported():
    c, fid = signup()
    workers = [{"role": "worker", "name": f"Worker {i}"} for i in range(60)]
    body = apply(c, pack(people=workers, vocabulary=[])).json()
    pins = [x["pin"] for x in body["credentials"]]
    assert len(pins) == 60 and len(set(pins)) == 60
    for pin in pins:
        assert re.fullmatch(r"\d{4}", pin) and passwords.pin_problem(pin) is None
    # a stored hash verifies the printed PIN, and no plain PIN is anywhere in the export
    row = next(u for u in accounts.list_users(fid) if u["name"] == "Worker 0")
    assert passwords.verify_secret(body["credentials"][0]["pin"], row["pin_hash"])
    exported = json.dumps(req(c, "GET", "/api/factory-pack/export").json())
    assert not any(f'"{pin}"' in exported for pin in pins)
    assert "pin_hash" not in exported
    again = apply(c, pack(people=workers, vocabulary=[])).json()
    assert again["credentials"] == []


def test_supervisor_needs_an_email_and_workers_do_not_take_one():
    c, _ = signup()
    p = pack(people=[{"role": "supervisor", "name": "NoMail"}, {"role": "worker", "name": "W", "email": "w@x.example"}])
    errs = {e["path"] for e in preview(c, p).json()["errors"]}
    assert errs == {"people[0].email", "people[1].email"}


def test_audio_consent_off_never_deletes_clips():
    c, fid = signup()
    consent.set_consent(fid, enabled=True, retention_days=30, agreed_by="Asha")
    body = apply(c, pack(settings={"audio_consent": False})).json()
    assert consent.get_consent(fid)["enabled"] is True
    assert any(w["path"] == "settings.audio_consent" for w in body["warnings"])


def test_pack_hindi_factory_name_becomes_the_branding_name_and_is_exported():
    from server.api import routes_branding
    from server.pack import service
    from server.store import accounts
    import uuid
    fid = accounts.create_factory_with_owner("Brand Test", "Owner", f"b{uuid.uuid4().hex[:8]}@x.test", "h")[0]["id"]
    pack = {"pack_version": 1, "factory": {"name": "Brand Test", "name_hi": "  ब्रांड   टेस्ट "}}
    service.apply(fid, pack, agreed_by="Owner")
    assert routes_branding.read_brand(fid)["name_hi"] == "ब्रांड टेस्ट"
    assert service.export_pack(fid)["factory"]["name_hi"] == "ब्रांड टेस्ट"
