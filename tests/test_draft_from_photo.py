"""Photo of a paper register -> draft register. The Gemini client is always a fake; nothing here calls the network."""
import json
import struct
import zlib
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from server import config
from server.drafting import photo_register
from server.registers import store
from tests.test_studio import (_req, create_supervisor, create_worker_client, isolated_env,  # noqa: F401
                               new_client, signup_owner)


def _png() -> bytes:
    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))
    raw = zlib.compress(b"\x00\xff\xff\xff")
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", raw) + chunk(b"IEND", b""))


GOOD = {
    "name_en": "Furnace log", "name_hi": "भट्टी रजिस्टर",
    "fields": [
        {"key": "Batch No", "label_en": "Batch no", "label_hi": "बैच नं", "type": "number", "integer": True,
         "spoken_aliases": ["batch", "बैच"]},
        {"key": "temp", "label_en": "Temperature", "label_hi": "तापमान", "type": "number", "unit": "C",
         "min": 0, "max": 1200, "spoken_aliases": ["temp", "tapman", "तापमान"], "spoken_units": ["degree"]},
        {"key": "ok", "label_en": "Checked OK", "label_hi": "ठीक", "type": "yes_no", "spoken_aliases": ["ok"]},
    ],
    "rules": [{"id": "temp_high", "field": "temp", "op": "above", "max": 900, "action": "needs_review",
               "message_en": "Too hot", "message_hi": "बहुत गरम"}],
    "notes": ["Hindi labels are my translation."],
}


def fake_ai(monkeypatch, payload):
    client = MagicMock()
    text = payload if isinstance(payload, str) else json.dumps(payload)
    client.models.generate_content.return_value = SimpleNamespace(text=text)
    monkeypatch.setattr(photo_register, "_client", client)
    monkeypatch.setattr(photo_register.config, "live_configured", MagicMock(return_value=True))
    return client


def post(client, data=None, content_type="image/png", name="p.png"):
    return _req_upload(client, data if data is not None else _png(), content_type, name)


def _req_upload(client, data, content_type, name):
    token = getattr(client, "_csrf", None) or client.get("/api/auth/me").json()["csrf"]
    client._csrf = token
    return client.post("/api/registers/draft-from-photo", files={"file": (name, data, content_type)},
                       headers={"X-CSRF-Token": token})


def test_valid_output_returns_validated_template_and_saves_nothing(monkeypatch):
    owner, _ = signup_owner()
    fake = fake_ai(monkeypatch, GOOD)
    factory = owner.get("/api/auth/me").json()["factory"]["id"]
    before = len(store.list_registers(factory))
    r = post(owner)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["template"]["id"] == "furnace_log"
    assert [f["key"] for f in body["template"]["fields"]] == ["batch_no", "temp", "ok"]
    assert body["template"]["rules"][0]["max"] == 900
    assert "Hindi labels are my translation." in body["notes"]
    assert len(store.list_registers(factory)) == before
    fake.models.generate_content.assert_called_once()


def test_prompt_is_only_instructions_and_the_image(monkeypatch):
    owner, _ = signup_owner(factory_name="Secret Works Pvt", name="Asha Secret")
    fake = fake_ai(monkeypatch, GOOD)
    assert post(owner).status_code == 200
    contents = fake.models.generate_content.call_args.kwargs["contents"]
    assert len(contents) == 2 and contents[0] == photo_register.PROMPT
    assert contents[1].inline_data.data == _png()
    assert "Secret" not in contents[0]


def test_bad_fields_are_repaired_and_reported():
    raw = {"name_en": "x" * 200, "fields": [
        {"label_en": "Weight", "type": "number", "min": 50, "max": 10, "spoken_aliases": ["w"] * 50},
        {"label_en": "Weight", "type": "nonsense"},
        {"label_en": "Grade", "type": "choice", "choices": []},
        {"type": "text"},
    ], "rules": []}
    template, notes = photo_register.build_template(json.dumps(raw))
    keys = [f["key"] for f in template["fields"]]
    assert keys == ["weight", "weight_2", "grade"] and len(set(keys)) == 3
    assert "min" not in template["fields"][0] and len(template["fields"][0]["spoken_aliases"]) == 1
    assert template["fields"][1]["type"] == "text"
    assert template["fields"][2]["type"] == "text"
    assert len(template["name_en"]) == 80
    assert any("min was above max" in n for n in notes) and any("no readable heading" in n for n in notes)


def test_rules_on_unknown_or_wrong_fields_are_dropped():
    raw = dict(GOOD, rules=[
        {"id": "a", "field": "ghost", "op": "above", "max": 5},
        {"id": "b", "field": "ok", "op": "above", "max": 5},  # numeric op on a yes/no field
        {"id": "c", "field": "temp", "op": "above"},  # no number
        {"id": "d", "field": "temp", "op": "outside", "min": 100, "max": 500},
    ])
    template, notes = photo_register.build_template(json.dumps(raw))
    assert [r["id"] for r in template["rules"]] == ["d"]
    assert sum("Dropped" in n for n in notes) == 3


def test_no_visible_limits_means_no_rules():
    template, _ = photo_register.build_template(json.dumps(dict(GOOD, rules=[])))
    assert template["rules"] == []


def test_builtin_id_is_avoided():
    template, _ = photo_register.build_template(json.dumps(dict(GOOD, name_en="Production")))
    assert template["id"] != "production"


def test_unusable_output_is_422_with_notes(monkeypatch):
    owner, _ = signup_owner()
    fake_ai(monkeypatch, {"fields": [], "notes": ["This is a photo of a cat."]})
    r = post(owner)
    assert r.status_code == 422 and r.json()["notes"] == ["This is a photo of a cat."]
    fake_ai(monkeypatch, "not json at all")
    r = post(owner)
    assert r.status_code == 422 and r.json()["notes"]


def test_no_ai_configured_is_503_with_friendly_message():
    owner, _ = signup_owner()
    r = post(owner)
    assert r.status_code == 503 and r.json()["error"] == "gemini_not_configured"
    assert "template" in r.json()["message"]


def test_worker_and_supervisor_get_403(monkeypatch):
    owner, _ = signup_owner()
    fake = fake_ai(monkeypatch, GOOD)
    worker, _wid = create_worker_client(owner)
    supervisor = create_supervisor(owner)
    assert post(worker).status_code == 403
    assert post(supervisor).status_code == 403
    assert new_client().post("/api/registers/draft-from-photo",
                             files={"file": ("p.png", _png(), "image/png")}).status_code in (401, 403)
    fake.models.generate_content.assert_not_called()


def test_oversized_and_wrong_type_uploads_are_rejected(monkeypatch):
    owner, _ = signup_owner()
    fake = fake_ai(monkeypatch, GOOD)
    big = _png() + b"0" * (5 * 1024 * 1024)
    assert post(owner, big).status_code == 413
    assert post(owner, b"%PDF-1.4 not an image", "application/pdf", "a.pdf").status_code == 415
    assert post(owner, _png(), "image/jpeg").status_code == 415  # claims jpeg, is png
    fake.models.generate_content.assert_not_called()


def test_timeout_is_504_and_failure_is_502(monkeypatch):
    owner, _ = signup_owner()
    fake = fake_ai(monkeypatch, GOOD)
    fake.models.generate_content.side_effect = TimeoutError()
    assert post(owner).status_code == 504
    fake.models.generate_content.side_effect = RuntimeError("secret detail")
    r = post(owner)
    assert r.status_code == 502 and "secret" not in r.text


def test_call_is_counted_in_usage(monkeypatch):
    from server import usage
    owner, _ = signup_owner()
    fake_ai(monkeypatch, GOOD)
    assert post(owner).status_code == 200
    import sqlite3
    with sqlite3.connect(config.data_dir() / "usage.db") as conn:
        rows = conn.execute("SELECT kind, ok FROM usage").fetchall()
    assert ("draft", 1) in rows
