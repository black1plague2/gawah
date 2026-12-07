"""Tests for the industry template library under server/studio/templates/."""
import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.auth import passwords
from server.main import app
from server.registers import engine, voice
from server.registers.template import RegisterTemplate
from server.studio import templates as studio_templates

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "server" / "studio" / "templates"
CORE_IDS = {
    "production",
    "safety_inspection",
    "maintenance",
    "inventory",
    "quality_control",
    "shift_handover",
}
EXPECTED_NEW_IDS = {
    "mould_change",
    "loom_production",
    "dyeing_batch",
    "stitching_output",
    "batch_weight",
    "cold_store_temp",
    "sanitation_check",
    "reactor_batch",
    "cnc_job_card",
    "welding_inspection",
    "auto_dimension_check",
    "print_run",
    "generator_diesel",
    "boiler_compressor",
    "shift_attendance",
}


def _all_template_files() -> list[Path]:
    return sorted(TEMPLATES_DIR.glob("*.json"))


def _load_template(path: Path) -> RegisterTemplate:
    return RegisterTemplate.model_validate(json.loads(path.read_text(encoding="utf-8")))


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(passwords, "N", 2 ** 10)
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "template-lib-secret-" + "x" * 32)
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    monkeypatch.setenv("GAWAH_SIGNUP_OPEN", "1")


def test_template_count_unique_ids_and_matching_filenames():
    files = _all_template_files()
    stems = [p.stem for p in files]
    assert len(stems) == len(set(stems))
    assert CORE_IDS.issubset(set(stems))
    new_stems = set(stems) - CORE_IDS
    assert 12 <= len(new_stems) <= 15
    assert new_stems == EXPECTED_NEW_IDS

    seen_ids: set[str] = set()
    for path in files:
        tpl = _load_template(path)
        assert tpl.id == path.stem, f"{path.name}: id {tpl.id!r} != filename stem {path.stem!r}"
        assert tpl.id not in seen_ids
        seen_ids.add(tpl.id)


def test_every_template_passes_engine_and_has_bilingual_unique_aliases():
    for path in _all_template_files():
        tpl = _load_template(path)
        assert tpl.name_en and tpl.name_hi, f"{tpl.id}: missing bilingual template name"
        assert tpl.fields, f"{tpl.id}: no fields"
        seen_aliases: dict[str, str] = {}
        for field in tpl.fields:
            assert field.label_en.strip(), f"{tpl.id}.{field.key} missing English label"
            assert field.label_hi.strip(), f"{tpl.id}.{field.key} missing Hindi label"
            assert len(field.spoken_aliases) >= 2, f"{tpl.id}.{field.key} needs >= 2 spoken_aliases"
            for alias in field.spoken_aliases:
                norm = alias.strip().casefold()
                assert norm
                owner = seen_aliases.get(norm)
                assert owner is None, (
                    f"{tpl.id}: alias {alias!r} shared between {owner!r} and {field.key!r}"
                )
                seen_aliases[norm] = field.key


def test_new_templates_evaluate_rules_in_engine():
    cases = {
        "mould_change": (
            {"machines": [{"name": "Press 1"}]},
            {"machine": "Press 1", "mould_no": "M-12", "changeover_min": 20, "trial_shots": 5, "first_piece_ok": True},
            {"machine": "Press 1", "mould_no": "M-12", "changeover_min": 65, "trial_shots": 12, "first_piece_ok": False},
        ),
        "loom_production": (
            {"machines": [{"name": "Loom 1"}]},
            {"machine": "Loom 1", "beam_no": "B-4", "meters": 180.5, "picks": 64, "warp_breaks": 2},
            {"machine": "Loom 1", "beam_no": "B-4", "meters": 120, "picks": 64, "warp_breaks": 15},
        ),
        "dyeing_batch": (
            None,
            {"batch_no": 14, "temperature_c": 115, "duration_min": 45, "shade_ok": True},
            {"batch_no": 14, "temperature_c": 145, "duration_min": 45, "shade_ok": False},
        ),
        "stitching_output": (
            None,
            {"line_name": "Line 1", "style_no": "ST-9", "pieces_done": 320, "alter_pcs": 4, "rejects": 2},
            {"line_name": "Line 1", "style_no": "ST-9", "pieces_done": 320, "alter_pcs": 22, "rejects": 14},
        ),
        "batch_weight": (
            None,
            {"batch_no": 7, "target_weight_g": 500, "actual_weight_g": 501.5, "seal_ok": True},
            {"batch_no": 7, "target_weight_g": 500, "actual_weight_g": 475, "seal_ok": False},
        ),
        "cold_store_temp": (
            None,
            {"chamber": "chiller_1", "temperature_c": 4, "door_sealed": True},
            {"chamber": "chiller_1", "temperature_c": 11, "door_sealed": False},
        ),
        "sanitation_check": (
            None,
            {"area": "Packing room", "cleaned_ok": True, "sanitizer_used": True, "pest_signs": False},
            {"area": "Packing room", "cleaned_ok": False, "sanitizer_used": True, "pest_signs": True},
        ),
        "reactor_batch": (
            None,
            {"batch_no": 3, "temperature_c": 80, "pressure_bar": 3.5, "hold_min": 90},
            {"batch_no": 3, "temperature_c": 125, "pressure_bar": 9.0, "hold_min": 90},
        ),
        "cnc_job_card": (
            {"machines": [{"name": "CNC 1"}]},
            {"machine": "CNC 1", "part_no": "R-204", "quantity": 100, "ok_qty": 98, "ng_qty": 2},
            {"machine": "CNC 1", "part_no": "R-204", "quantity": 100, "ok_qty": 90, "ng_qty": 10},
        ),
        "welding_inspection": (
            None,
            {"batch_no": 11, "amperes": 150, "weld_ok": True, "defect_type": "none"},
            {"batch_no": 11, "amperes": 210, "weld_ok": False, "defect_type": "crack"},
        ),
        "auto_dimension_check": (
            None,
            {"part_no": "AX-19", "sample_qty": 10, "dimension_mm": 25.0, "go_nogo": "go"},
            {"part_no": "AX-19", "sample_qty": 10, "dimension_mm": 25.6, "go_nogo": "no_go"},
        ),
        "print_run": (
            None,
            {"job_no": "J-88", "sheets": 5000, "waste_sheets": 25, "colour_ok": True},
            {"job_no": "J-88", "sheets": 5000, "waste_sheets": 110, "colour_ok": False},
        ),
        "generator_diesel": (
            None,
            {"run_hours": 4.5, "diesel_liters": 40, "tank_level_pct": 75, "coolant_ok": True},
            {"run_hours": 4.5, "diesel_liters": 40, "tank_level_pct": 12, "coolant_ok": False},
        ),
        "boiler_compressor": (
            {"machines": [{"name": "Boiler 1"}]},
            {"machine": "Boiler 1", "pressure_bar": 7, "temperature_c": 165, "safety_valve_ok": True},
            {"machine": "Boiler 1", "pressure_bar": 14, "temperature_c": 165, "safety_valve_ok": False},
        ),
        "shift_attendance": (
            None,
            {"shift": "shift_a", "section": "Moulding", "present_count": 24, "absent_count": 1, "shortage": False},
            {"shift": "shift_b", "section": "Moulding", "present_count": 18, "absent_count": 7, "shortage": True},
        ),
    }
    assert set(cases) == EXPECTED_NEW_IDS
    for tpl_id, (station, good_vals, bad_vals) in cases.items():
        tpl = _load_template(TEMPLATES_DIR / f"{tpl_id}.json")
        clean_good, errs_good = engine.validate_values(tpl, station, good_vals)
        assert errs_good == [], (tpl_id, errs_good)
        assert engine.entry_status(engine.fired_rules(tpl, clean_good)) == "saved"

        clean_bad, errs_bad = engine.validate_values(tpl, station, bad_vals)
        assert errs_bad == [], (tpl_id, errs_bad)
        fired = engine.fired_rules(tpl, clean_bad)
        assert fired, tpl_id
        assert engine.entry_status(fired) == "needs_review"


def test_from_template_works_for_every_new_template(monkeypatch):
    # If templates.py still hardcodes the 6 starter slugs, inject the folder JSONs so
    # create_from_template and POST /api/registers/from-template are exercised end-to-end.
    if studio_templates.get_template("loom_production") is None:
        all_tpls = {p.stem: _load_template(p) for p in _all_template_files()}
        monkeypatch.setattr(studio_templates, "_load_all", lambda: all_tpls)

    client = TestClient(app, base_url="http://testserver")
    token = client.get("/api/auth/me").json()["csrf"]
    signup = client.post(
        "/api/auth/signup",
        json={
            "factory_name": "Bansal Auto & Packaging",
            "name": "Garv",
            "email": f"owner-{uuid.uuid4().hex[:8]}@example.com",
            "password": "correct horse 7",
        },
        headers={"X-CSRF-Token": token},
    )
    assert signup.status_code == 201, signup.text
    token = client.get("/api/auth/me").json()["csrf"]

    for slug in sorted(EXPECTED_NEW_IDS):
        resp = client.post(
            "/api/registers/from-template",
            json={"template_id": slug},
            headers={"X-CSRF-Token": token},
        )
        assert resp.status_code == 201, (slug, resp.text)
        body = resp.json()
        assert body["id"] == slug
        assert body["version"] == 1


def test_hinglish_voice_parser_matches_aliases_on_three_new_templates():
    # 1. Dyeing batch: single Hinglish utterance fills all 4 fields
    dyeing = _load_template(TEMPLATES_DIR / "dyeing_batch.json")
    r1 = voice.parse(dyeing, None, "batch chaudah, tapman 115 degree, samay 45 minute, shade haan")
    assert r1["status"] == "complete", r1
    assert r1["values"] == {
        "batch_no": 14,
        "temperature_c": 115,
        "duration_min": 45,
        "shade_ok": True,
    }

    # 2. Cold-store temperature log: choice + dial temperature + yes/no
    cold = _load_template(TEMPLATES_DIR / "cold_store_temp.json")
    r2 = voice.parse(cold, None, "chiller ek, तापमान चार डिग्री, दरवाज़ा हाँ")
    assert r2["status"] == "complete", r2
    assert r2["values"] == {
        "chamber": "chiller_1",
        "temperature_c": 4,
        "door_sealed": True,
    }

    # 3. Boiler & compressor log: station machine choice + pressure bar + temperature + valve yes/no
    boiler = _load_template(TEMPLATES_DIR / "boiler_compressor.json")
    station = {
        "id": "utility-1",
        "machines": [
            {"name": "Boiler 1", "name_hi": "बॉयलर 1", "aliases": ["boiler 1", "बॉयलर 1"]},
            {"name": "Compressor 2", "name_hi": "कम्प्रेसर 2", "aliases": ["compressor 2", "कम्प्रेसर 2"]},
        ],
    }
    r3 = voice.parse(boiler, station, "बॉयलर 1, प्रेशर सात बार, तापमान 165 डिग्री, वाल्व हाँ")
    assert r3["status"] == "complete", r3
    assert r3["values"] == {
        "machine": "Boiler 1",
        "pressure_bar": 7,
        "temperature_c": 165,
        "safety_valve_ok": True,
    }


def test_every_template_file_is_offered_with_an_industry_group():
    from server.studio.templates import CATEGORIES, CATEGORY_OF
    ids = [t.id for t in studio_templates.list_templates()]
    assert len(ids) == len(_all_template_files()) == 21
    assert ids[:6] == ["production", "safety_inspection", "maintenance", "inventory", "quality_control", "shift_handover"]
    assert set(CATEGORY_OF) == set(ids)  # a new file must be given a group here
    assert set(CATEGORY_OF.values()) <= set(CATEGORIES)
