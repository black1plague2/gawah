"""Tests for Gawah Studio: 6 starter templates, draft/versioning, role checks, tenancy, setup wizard, QR sheets, CSP."""
import copy
import re
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import config
from server.auth import passwords
from server.main import app
from server.registers import engine
from server.registers.template import RegisterTemplate
from server.studio import templates as studio_templates

PASSWORD = "correct horse 7"


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(passwords, "N", 2 ** 10)
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "studio-test-secret-" + "x" * 32)
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    monkeypatch.setenv("GAWAH_SIGNUP_OPEN", "1")


def new_client() -> TestClient:
    return TestClient(app, base_url="http://testserver")


def _csrf(client: TestClient) -> str:
    return client.get("/api/auth/me").json()["csrf"]


def _req(client: TestClient, method: str, url: str, body=None):
    for attempt in range(2):
        token = getattr(client, "_csrf", None) or _csrf(client)
        client._csrf = token
        resp = client.request(method, url, json=body, headers={"X-CSRF-Token": token})
        if resp.status_code != 403 or resp.json().get("error") != "csrf" or attempt:
            if resp.status_code < 300:
                try:
                    data = resp.json()
                    if isinstance(data, dict) and data.get("csrf"):
                        client._csrf = data["csrf"]
                except Exception:
                    pass
            return resp
        client._csrf = _csrf(client)
    return resp


def signup_owner(factory_name="Acme Plastics", name="Asha"):
    c = new_client()
    email = f"owner-{uuid.uuid4().hex[:8]}@example.com"
    r = _req(c, "POST", "/api/auth/signup", {
        "factory_name": factory_name,
        "name": name,
        "email": email,
        "password": PASSWORD,
    })
    assert r.status_code == 201, r.text
    return c, r.json()


def create_supervisor(owner_client, name="Suresh"):
    email = f"sup-{uuid.uuid4().hex[:8]}@example.com"
    r = _req(owner_client, "POST", "/api/users", {
        "role": "supervisor",
        "name": name,
        "email": email,
        "password": PASSWORD,
    })
    assert r.status_code == 201, r.text
    sup = new_client()
    login = _req(sup, "POST", "/api/auth/login", {"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return sup


def create_worker_client(owner_client, name="Ravi", pin="2580"):
    u = _req(owner_client, "POST", "/api/users", {"role": "worker", "name": name, "pin": pin})
    assert u.status_code == 201, u.text
    wid = u.json()["user"]["id"]
    session = {n: v for n, v in owner_client.cookies.items() if "session" in n}
    dev = _req(owner_client, "POST", "/api/auth/device", {"label": "Line phone"})
    assert dev.status_code == 201, dev.text
    wclient = new_client()
    for cookie_name, cookie_val in owner_client.cookies.items():
        if "device" in cookie_name:
            wclient.cookies.set(cookie_name, cookie_val)
    for cookie_name, cookie_val in session.items():  # making a station signs the owner out; keep them on "another phone"
        owner_client.cookies.set(cookie_name, cookie_val)
    login = _req(wclient, "POST", "/api/auth/worker-login", {"worker_id": wid, "pin": pin})
    assert login.status_code == 200, login.text
    return wclient, wid


# ---- 1. Six templates validation & engine checks ---------------------------------------------------------------

def test_all_six_templates_load_and_pass_engine_validation():
    loaded = studio_templates.list_templates()
    assert [t.id for t in loaded][:6] == [
        "production",
        "safety_inspection",
        "maintenance",
        "inventory",
        "quality_control",
        "shift_handover",
    ]
    for tpl in loaded[:6]:
        validated = RegisterTemplate.model_validate(tpl.model_dump(mode="json"))
        assert validated.fields
        assert validated.rules
        for f in validated.fields:
            assert f.label_hi, f"{tpl.id}.{f.key} missing Hindi label"
            assert f.spoken_aliases, f"{tpl.id}.{f.key} missing spoken_aliases"


@pytest.mark.parametrize("tpl_id, station, good_vals, bad_vals", [
    (
        "production",
        {"machines": [{"name": "Press 1"}]},
        {"batch_no": 12, "quantity": 250, "machine": "Press 1", "temperature_c": 180, "rejects": 2},
        {"batch_no": 12, "quantity": 250, "machine": "Press 1", "temperature_c": 220, "rejects": 2},
    ),
    (
        "safety_inspection",
        None,
        {"checklist_ok": True, "exit_clear": True, "hazards_found": False},
        {"checklist_ok": True, "exit_clear": True, "hazards_found": True, "hazard_notes": "Oil spill"},
    ),
    (
        "maintenance",
        {"machines": [{"name": "Lathe 1"}]},
        {"machine": "Lathe 1", "breakdown": "Belt loose", "repair_done": True, "downtime_min": 25},
        {"machine": "Lathe 1", "breakdown": "Motor burnt", "repair_done": False, "downtime_min": 90},
    ),
    (
        "inventory",
        None,
        {"material": "PP Granules", "received_qty": 100, "used_qty": 40, "remaining_qty": 60},
        {"material": "PP Granules", "received_qty": 10, "used_qty": 45, "remaining_qty": 5},
    ),
    (
        "quality_control",
        None,
        {"batch_no": 7, "measurement": 10.0, "defects": 1, "approved": True, "defect_type": "none"},
        {"batch_no": 7, "measurement": 12.2, "defects": 6, "approved": False, "defect_type": "dimension"},
    ),
    (
        "shift_handover",
        None,
        {"shift": "shift_a", "pending_work": "Batch 9 cooling", "incidents": False, "instructions": "Check oil"},
        {"shift": "shift_b", "pending_work": "Line stopped", "incidents": True, "instructions": "Call tech"},
    ),
])
def test_each_template_evaluates_saved_and_needs_review_in_engine(tpl_id, station, good_vals, bad_vals):
    tpl = studio_templates.get_template(tpl_id)
    assert tpl is not None
    clean_good, errs_good = engine.validate_values(tpl, station, good_vals)
    assert errs_good == [], (tpl_id, errs_good)
    assert engine.entry_status(engine.fired_rules(tpl, clean_good)) == "saved"

    clean_bad, errs_bad = engine.validate_values(tpl, station, bad_vals)
    assert errs_bad == [], (tpl_id, errs_bad)
    fired = engine.fired_rules(tpl, clean_bad)
    assert fired
    assert engine.entry_status(fired) == "needs_review"


# ---- 2. from-template -> edit -> publish -> versioning & old entries untouched --------------------------------

def test_from_template_edit_publish_creates_new_version_and_keeps_old_entries_untouched():
    owner, _ = signup_owner()

    # Create v1 from quality_control template
    created = _req(owner, "POST", "/api/registers/from-template", {"template_id": "quality_control"})
    assert created.status_code == 201, created.text
    reg_v1 = created.json()
    assert reg_v1["id"] == "quality_control"
    assert reg_v1["version"] == 1

    # Attach to station
    st = _req(owner, "POST", "/api/stations", {
        "id": "qc-bench-1",
        "name": "QC Bench 1",
        "name_hi": "गुणवत्ता बेंच 1",
        "machines": [],
        "register_ids": ["quality_control"],
    })
    assert st.status_code == 201, st.text

    # Save an entry under version 1
    entry_v1 = _req(owner, "POST", "/api/entries", {
        "station_id": "qc-bench-1",
        "register_id": "quality_control",
        "values": {"batch_no": 4, "measurement": 10.0, "defects": 1, "approved": True},
        "source": "manual",
    })
    assert entry_v1.status_code == 201, entry_v1.text
    saved_v1 = entry_v1.json()
    assert saved_v1["register_version"] == 1
    assert saved_v1["status"] == "saved"

    # Edit in Studio: tighten defects rule + add an inspector_note field, then publish v2
    edited = copy.deepcopy(reg_v1)
    edited.pop("version", None)
    edited["fields"].append({
        "key": "inspector_note",
        "label_en": "Inspector note",
        "label_hi": "निरीक्षक नोट",
        "type": "text",
        "required": False,
        "spoken_aliases": ["note", "नोट"],
    })
    for r in edited["rules"]:
        if r["id"] == "defects_high":
            r["max"] = 0
    pub_v2 = _req(owner, "POST", "/api/registers", edited)
    assert pub_v2.status_code == 201, pub_v2.text
    assert pub_v2.json()["version"] == 2

    # New entry uses v2 and triggers the tightened rule
    entry_v2 = _req(owner, "POST", "/api/entries", {
        "station_id": "qc-bench-1",
        "register_id": "quality_control",
        "values": {"batch_no": 5, "measurement": 10.0, "defects": 1, "approved": True, "inspector_note": "Scratch"},
        "source": "manual",
    })
    assert entry_v2.status_code == 201, entry_v2.text
    assert entry_v2.json()["register_version"] == 2
    assert entry_v2.json()["status"] == "needs_review"

    # Old entry still keeps version 1 and original seal/status, and v1 schema is intact
    entries = owner.get("/api/entries").json()["entries"]
    old = next(e for e in entries if e["id"] == saved_v1["id"])
    assert old["register_version"] == 1
    assert old["status"] == "saved"
    assert old["seal_hash"] == saved_v1["seal_hash"]
    assert owner.get("/api/registers/quality_control?version=1").json()["rules"][1]["max"] == 3
    assert owner.get("/api/registers/quality_control").json()["version"] == 2


def test_production_template_copies_to_non_builtin_id_and_refuses_reserved_production_id():
    owner, _ = signup_owner()
    first = _req(owner, "POST", "/api/registers/from-template", {"template_id": "production"})
    assert first.status_code == 201, first.text
    assert first.json()["id"] == "production_log"
    assert len(first.json()["fields"]) == 5  # batch_no, quantity, machine, temperature_c, rejects

    second = _req(owner, "POST", "/api/registers/from-template", {"template_id": "production"})
    assert second.status_code == 201
    assert second.json()["id"] == "production_log_2"

    bad = _req(owner, "POST", "/api/registers/from-template", {"template_id": "production", "register_id": "production"})
    assert bad.status_code == 422
    assert owner.post("/api/registers/from-template", json={"template_id": "nope"},
                      headers={"X-CSRF-Token": _csrf(owner)}).status_code == 404


# ---- 3. Role checks --------------------------------------------------------------------------------------------

def test_role_checks_for_studio_and_templates():
    owner, _ = signup_owner()
    sup = create_supervisor(owner)
    worker, _ = create_worker_client(owner)
    anon = new_client()

    # Anonymous gets 401
    assert anon.get("/api/templates").status_code == 401
    assert _req(anon, "POST", "/api/registers/from-template", {"template_id": "maintenance"}).status_code == 401
    assert anon.get("/api/studio/factory").status_code == 401

    # GET /api/templates allowed for all 3 roles
    for client in (worker, sup, owner):
        r = client.get("/api/templates")
        assert r.status_code == 200
        assert len(r.json()["templates"]) == 21

    # Worker & supervisor get 403 on Studio writes and owner-only factory routes
    for client in (worker, sup):
        assert _req(client, "POST", "/api/registers/from-template", {"template_id": "maintenance"}).status_code == 403
        assert _req(client, "POST", "/api/registers", {
            "id": "custom_x", "name_en": "X", "fields": [{"key": "a", "label_en": "A", "type": "text"}],
        }).status_code == 403
        assert client.get("/api/studio/factory").status_code == 403
        assert _req(client, "PUT", "/api/studio/factory", {"name": "Hacked"}).status_code == 403
        assert _req(client, "PATCH", "/api/studio/factory", {"name": "Hacked"}).status_code == 403


# ---- 4. Cross-factory tenancy isolation ------------------------------------------------------------------------

def test_cross_factory_tenancy_isolation():
    owner_a, _ = signup_owner("Factory Alpha", "Asha")
    owner_b, _ = signup_owner("Factory Beta", "Bala")

    # Factory A creates a custom register, updates factory name, creates a station
    r_reg = _req(owner_a, "POST", "/api/registers/from-template", {
        "template_id": "inventory",
        "register_id": "alpha_stock",
    })
    assert r_reg.status_code == 201
    assert _req(owner_a, "PUT", "/api/studio/factory", {"name": "Alpha Renamed"}).status_code == 200
    assert _req(owner_a, "POST", "/api/stations", {
        "id": "alpha-store",
        "name": "Alpha Store",
        "name_hi": "अल्फा स्टोर",
        "machines": [],
        "register_ids": ["alpha_stock"],
    }).status_code == 201

    # Factory B cannot see or mutate Factory A's data
    assert owner_b.get("/api/registers/alpha_stock").status_code == 404
    assert [r["id"] for r in owner_b.get("/api/registers").json()["registers"]] == []  # the built-in production register is hidden from real factories
    assert owner_b.get("/api/stations/alpha-store").status_code == 404
    assert owner_b.get("/api/stations").json()["stations"] == []
    assert owner_b.get("/api/studio/factory").json()["name"] == "Factory Beta"

    # Factory B updating its own factory name does not affect Factory A
    assert _req(owner_b, "PATCH", "/api/studio/factory", {"name": "Beta New"}).status_code == 200
    assert owner_a.get("/api/studio/factory").json()["name"] == "Alpha Renamed"

    # Factory B cannot post entries to Factory A's station
    bad_entry = _req(owner_b, "POST", "/api/entries", {
        "station_id": "alpha-store",
        "register_id": "alpha_stock",
        "values": {"material": "Steel", "received_qty": 10, "used_qty": 2, "remaining_qty": 8},
        "source": "manual",
    })
    assert bad_entry.status_code == 422


# ---- 5. Setup wizard end-to-end API calls & pages + CSP checks -------------------------------------------------

def test_setup_wizard_five_steps_via_api():
    owner, _ = signup_owner("Initial Co", "Owner")

    # Step 1: Factory name
    step1 = _req(owner, "PUT", "/api/studio/factory", {"name": "Bharat Precision Works"})
    assert step1.status_code == 200 and step1.json()["name"] == "Bharat Precision Works"

    # Step 2: Pick templates
    for tid in ("production", "maintenance"):
        r = _req(owner, "POST", "/api/registers/from-template", {"template_id": tid})
        assert r.status_code == 201

    # Step 3: Add station & attach registers
    step3 = _req(owner, "POST", "/api/stations", {
        "id": "molding-bay",
        "name": "Molding Bay",
        "name_hi": "मोल्डिंग बे",
        "machines": [{"name": "Molder 1", "name_hi": ""}, {"name": "Molder 2", "name_hi": ""}],
        "register_ids": ["production_log", "maintenance"],
    })
    assert step3.status_code == 201

    # Step 4: Add workers (name + 4-digit PIN)
    step4 = _req(owner, "POST", "/api/users", {"role": "worker", "name": "Mohan", "pin": "2580"})
    assert step4.status_code == 201

    # Step 5: Stations ready for QR printing
    stations = owner.get("/api/stations").json()["stations"]
    assert [s["id"] for s in stations] == ["molding-bay"]
    assert stations[0]["name_hi"] == "मोल्डिंग बे"


@pytest.mark.parametrize("path", ["/studio", "/setup", "/setup/qr"])
def test_studio_and_setup_pages_have_security_headers_auth_js_and_no_inline_code(path):
    c, _ = signup_owner()  # the pages are only for signed-in owners and supervisors
    r = c.get(path)
    assert r.status_code == 200
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") == "SAMEORIGIN"
    assert r.headers.get("referrer-policy") == "no-referrer"

    html = r.text
    assert '<script src="/shared/auth.js"></script>' in html
    assert "<style" not in html.lower()
    # Every <script> tag must have src= and empty body
    for attrs, body in re.findall(r"<script\b([^>]*)>(.*?)</script>", html, re.S | re.I):
        assert re.search(r"\bsrc\s*=", attrs), f"inline script found in {path}"
        assert not body.strip(), f"non-empty script body in {path}"
    # No inline event handlers like onclick=
    assert not re.search(r"\son[a-z]+\s*=", html, re.I), f"inline event handler in {path}"


def test_static_assets_vendored_qrcode_and_print_css():
    c = new_client()
    for asset in ("/studio/studio.js", "/studio/studio-model.js", "/studio/studio.css",
                  "/setup/setup.js", "/setup/setup.css", "/setup/qr.js", "/setup/qr.css",
                  "/vendor/qrcode.js"):
        r = c.get(asset)
        assert r.status_code == 200, asset

    qr_js = c.get("/vendor/qrcode.js").text
    assert "qrcode" in qr_js
    assert (config.WEB_DIR / "vendor" / "qrcode-LICENSE.txt").is_file()

    qr_css = c.get("/setup/qr.css").text
    assert "@media print" in qr_css
    assert "repeat(2" in qr_css and "repeat(4" in qr_css


# ---- 6. QR sheet, 360 px layout, Hindi content, wizard-only-owner, second-factory publish -------------------------

def test_qr_sheet_is_eight_per_a4_page_with_station_url_and_both_names():
    js = (config.WEB_DIR / "setup" / "qr.js").read_text(encoding="utf-8")
    css = (config.WEB_DIR / "setup" / "qr.css").read_text(encoding="utf-8")
    assert "STICKERS_PER_PAGE = 8" in js
    assert "/s/${encodeURIComponent(station.id)}" in js and "location.origin" in js
    names = (config.WEB_DIR / "setup" / "qr-names.js").read_text(encoding="utf-8")
    assert "names.hi" in js and "names.en" in js and "station.name_hi" in names and "station.name" in names
    assert "repeat(2" in css and "repeat(4" in css  # 2 x 4 = 8 stickers
    assert "size: A4" in css and "break-after: page" in css


@pytest.mark.parametrize("page", ["studio/studio.html", "setup/setup.html", "setup/qr.html"])
def test_pages_are_phone_friendly_and_load_auth_js_first(page):
    html = (config.WEB_DIR / page).read_text(encoding="utf-8")
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in html
    assert html.index("/shared/auth.js") < html.index("type=\"module\"") if 'type="module"' in html else True
    folder = page.split("/")[0]
    css = "".join(p.read_text(encoding="utf-8") for p in (config.WEB_DIR / folder).glob("*.css"))
    assert "@media" in css


def test_templates_have_devanagari_labels_and_hinglish_spoken_words():
    for tpl in studio_templates.list_templates():
        assert re.search(r"[\u0900-\u097F]", tpl.name_hi), tpl.id
        for f in tpl.fields:
            assert re.search(r"[\u0900-\u097F]", f.label_hi), (tpl.id, f.key)
            assert any(re.search(r"[\u0900-\u097F]", a) for a in f.spoken_aliases), (tpl.id, f.key, "no Hindi alias")
            assert any(re.fullmatch(r"[A-Za-z0-9 .]+", a) for a in f.spoken_aliases), (tpl.id, f.key, "no Latin alias")


def test_second_factory_can_publish_same_id_without_touching_first():
    owner_a, _ = signup_owner("Alpha")
    owner_b, _ = signup_owner("Beta")
    a = _req(owner_a, "POST", "/api/registers/from-template", {"template_id": "inventory"}).json()
    b = _req(owner_b, "POST", "/api/registers/from-template", {"template_id": "inventory"}).json()
    assert a["id"] == b["id"] == "inventory" and b["version"] == 1
    edited = copy.deepcopy(a)
    edited.pop("version", None)
    edited["name_en"] = "Alpha stock"
    assert _req(owner_a, "POST", "/api/registers", edited).json()["version"] == 2
    assert owner_b.get("/api/registers/inventory").json()["version"] == 1
    assert owner_b.get("/api/registers/inventory").json()["name_en"] != "Alpha stock"


def test_every_template_choice_has_a_hindi_label():
    """Worker choice lists show Hindi first, so no ready-made template may ship a choice without a Devanagari label."""
    seen = 0
    for tpl in studio_templates.list_templates():
        for field in tpl.fields:
            for choice in field.choices:
                seen += 1
                assert re.search(r"[\u0900-\u097F]", choice.label_hi), f"{tpl.id}.{field.key}.{choice.value}"
                assert choice.label_en, f"{tpl.id}.{field.key}.{choice.value}"
    assert seen >= 7
