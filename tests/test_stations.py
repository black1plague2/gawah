"""A second station from settings (the Moulding Line), through the HTTP API. The Oven Line stays the default."""
import re

import pytest
from fastapi.testclient import TestClient

from server.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


def parse(station_id, text, lang="hi"):
    r = client.post("/api/parse", json={"station_id": station_id, "text": text, "lang": lang})
    assert r.status_code == 200, r.text
    return r.json()


def flags(body):
    return body["flags"]["temp_out_of_limit"], body["flags"]["rejects_over_limit"]


def test_config_keeps_the_oven_line_as_default_and_lists_both_stations():
    body = client.get("/api/config").json()
    assert body["station"]["id"] == "oven-line"
    assert [s["id"] for s in body["stations"]] == ["oven-line", "moulding-line"]
    assert body["stations"][0] == body["station"]
    moulding = body["stations"][1]
    assert moulding["name"] == "Moulding Line"
    assert [s["id"] for s in moulding["samples"]] == ["m1", "m2"]
    assert moulding["example"] == moulding["samples"][0]["text"]


@pytest.mark.parametrize("text", ["Batch baarah, machine do, do sau bees degree, chaar reject",
                                  "बैच बारह, मशीन दो, दो सौ बीस डिग्री, चार रिजेक्ट"])
def test_moulding_sentence_parses_complete_with_the_hindi_machine_name(text):
    body = parse("moulding-line", text)
    assert body["status"] == "complete"
    assert body["fields"] == {"batch_no": 12, "machine": "Machine 2", "temperature_c": 220, "rejects": 4}
    assert flags(body) == (False, False)
    assert "मशीन 2" in body["say"]["text"]


def test_limits_are_read_per_station():
    assert flags(parse("moulding-line", "batch 14, machine 1, 230 degree, 7 reject")) == (False, False)
    assert flags(parse("oven-line", "batch 14, oven 1, 230 degree, 7 reject")) == (True, True)
    assert flags(parse("moulding-line", "batch 13, machine 1, 255 degree, 11 reject")) == (True, True)


@pytest.mark.parametrize("station_id, text", [("moulding-line", "batch 5, oven 2, 220 degree, 1 reject"),
                                              ("oven-line", "batch 5, machine 2, 180 degree, 1 reject")])
def test_machine_words_do_not_leak_between_stations(station_id, text):
    body = parse(station_id, text)
    assert body["fields"]["machine"] is None
    assert (body["status"], body["ask"]) == ("need_field", "machine")


def test_typed_field_stops_at_the_server_text_limit():
    # The server refuses text over 1000 characters; the operator's "Type instead" field stops there first.
    html = client.get("/operator").text
    assert re.search(r'<input id="typed"[^>]*\smaxlength="1000"[\s>]', html)


def test_sarvam_key_terms_cover_every_station():
    from server import stt_sarvam
    assert {"oven", "Oven 1", "Oven 2", "machine", "Machine 1", "Machine 2", "Machine 3"} <= set(stt_sarvam.KEYTERMS)
    assert len(stt_sarvam.KEYTERMS) <= 50  # Sarvam's documented maximum


def test_rows_check_the_machine_against_their_own_station():
    row = {"batch_no": 12, "temperature_c": 220, "rejects": 4, "transcript": "t", "source": "typed"}
    r = client.post("/api/rows", json={**row, "station_id": "moulding-line", "machine": "Machine 3"})
    assert r.status_code == 201, r.text
    assert (r.json()["station_name"], r.json()["operator"]) == ("Moulding Line", "Imran")
    r = client.post("/api/rows", json={**row, "station_id": "oven-line", "machine": "Machine 1"})
    assert r.status_code == 422
