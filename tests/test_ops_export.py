"""Excel export and the printable register: content, filters, seal hashes, and formula safety."""
import io
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from server import config
from server.main import app
from server.store import db
from tests.ops_helpers import save_row

IST = timezone(timedelta(hours=5, minutes=30))
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def clock(monkeypatch, tmp_path):
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    now = {"t": datetime(2026, 11, 20, 6, 0, tzinfo=timezone.utc)}
    monkeypatch.setattr(db, "now", lambda: now["t"])

    def set_ist(text):
        now["t"] = datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST).astimezone(timezone.utc)
    return set_ist


def sheet(response, name="Records"):
    assert response.status_code == 200, response.text
    return load_workbook(io.BytesIO(response.content))[name]


def values(ws):
    return [[c.value for c in row] for row in ws.iter_rows()]


def test_xlsx_has_rows_filters_and_each_rows_seal_hash(clock):
    client = TestClient(app)
    clock("2026-11-28 09:00:05")
    first = save_row(client, batch=21, machine="Oven 1", temp=196, rejects=7, transcript="बैच इक्कीस")
    clock("2026-11-28 14:45:02")
    second = save_row(client, batch=22, machine="Oven 2", temp=180, rejects=0)
    r = client.get("/api/rows.xlsx", params={"from": "2026-11-28", "to": "2026-11-28"})
    assert r.headers["content-type"] == XLSX
    assert r.headers["content-disposition"] == 'attachment; filename="gawah-oven-line-2026-11-28-to-2026-11-28.xlsx"'
    ws = sheet(r)
    table = values(ws)
    header = table[0]
    assert header[0] == "ID" and "Seal hash" in header and "Previous seal hash" in header
    seal_col, prev_col, when_col = header.index("Seal hash"), header.index("Previous seal hash"), header.index("Date and time (IST)")
    assert [row[header.index("Batch no")] for row in table[1:]] == [21, 22]
    assert [row[seal_col] for row in table[1:]] == [first["seal_hash"], second["seal_hash"]]
    assert table[2][prev_col] == first["seal_hash"]  # the chain is visible in the sheet
    assert table[1][when_col] == datetime(2026, 11, 28, 9, 0, 5)  # IST wall-clock, a real date cell
    assert table[1][header.index("Temperature out of limit")] == "Yes" and table[2][header.index("Rejects over limit")] == "No"
    assert table[1][header.index("Spoken text")] == "बैच इक्कीस"
    assert ws.auto_filter.ref and ws.freeze_panes == "A2"
    assert sheet(r, "About")["B2"].value == "Oven Line"
    assert "Seal chain intact" in dict(values(sheet(r, "About")))["Seal check at export time"]


def test_date_and_station_filters(clock):
    client = TestClient(app)
    clock("2026-11-28 09:00:00")
    save_row(client, batch=1)
    clock("2026-11-29 09:00:00")
    save_row(client, batch=2)
    other = [s for s in config.STATIONS if s != config.STATION["id"]]
    if other:
        save_row(client, batch=3, station=other[0], machine=config.STATIONS[other[0]]["machines"][0]["name"])

    def batches(**params):
        ws = sheet(client.get("/api/rows.xlsx", params=params))
        return [row[4] for row in values(ws)[1:]]
    assert batches(**{"from": "2026-11-28", "to": "2026-11-28"}) == [1]
    assert batches(**{"from": "2026-11-29", "to": "2026-11-29"}) == [2]
    assert batches(**{"from": "2026-11-28", "to": "2026-11-29"}) == [1, 2]
    if other:
        assert batches(station=other[0], **{"from": "2026-11-29", "to": "2026-11-29"}) == [3]
        assert batches(station="all", **{"from": "2026-11-29", "to": "2026-11-29"}) == [2, 3]


def test_demo_seed_rows_are_left_out_unless_asked_for(clock):
    client = TestClient(app)
    clock("2026-11-20 12:00:00")
    client.get("/api/rows")  # seeds the five demo rows
    span = {"from": "2026-11-20", "to": "2026-11-20"}
    assert len(values(sheet(client.get("/api/rows.xlsx", params=span)))) == 1  # header only
    assert len(values(sheet(client.get("/api/rows.xlsx", params={**span, "include_demo": "true"})))) == 6
    about = dict(values(sheet(client.get("/api/rows.xlsx", params=span), "About")))
    assert about["Demo seed rows left out"] == 5


def test_speech_that_looks_like_a_formula_stays_text(clock):
    client = TestClient(app)
    clock("2026-11-28 09:00:00")
    save_row(client, batch=5, transcript="=HYPERLINK(\"http://evil\",\"x\")")
    ws = sheet(client.get("/api/rows.xlsx", params={"from": "2026-11-28", "to": "2026-11-28"}))
    header = [c.value for c in ws[1]]
    cell = ws.cell(row=2, column=header.index("Spoken text") + 1)
    assert cell.data_type == "s" and cell.value.startswith("=HYPERLINK")


def test_review_decision_appears_next_to_the_row(clock):
    from server.domain.contracts import WitnessResult
    from server.store import reviews

    clock("2026-11-28 09:00:00")
    row = db.add_row(config.STATION, dict(batch_no=14, machine="Oven 1", temperature_c=180, rejects=2, transcript="t",
                                          source="typed", audio_url=None),
                     witness=WitnessResult(status="mismatch", reading=195, legible=True, reason="test"))
    reviews.create(row["id"], reviews.ReviewIn(decision="accept_dial", reviewer="Sunita"))
    ws = sheet(TestClient(app).get("/api/rows.xlsx", params={"from": "2026-11-28", "to": "2026-11-28"}))
    header = [c.value for c in ws[1]]
    line = [c.value for c in ws[2]]
    assert line[header.index("Needs review")] == "Yes" and line[header.index("Dial reading (°C)")] == 195
    assert (line[header.index("Review decision")], line[header.index("Reviewer")],
            line[header.index("Reviewed temperature (°C)")]) == ("accept_dial", "Sunita", 195)


def test_errors_for_unknown_station_and_bad_range():
    client = TestClient(app)
    assert client.get("/api/rows.xlsx", params={"station": "nope"}).status_code == 422
    assert client.get("/api/rows.xlsx", params={"from": "2026-11-29", "to": "2026-11-28"}).status_code == 422
    assert client.get("/api/register.html", params={"station": "nope"}).status_code == 422


def test_printable_register_is_html_with_print_css_and_escaped_text(clock):
    client = TestClient(app)
    clock("2026-11-28 09:00:00")
    row = save_row(client, batch=7, transcript="<script>alert(1)</script>")
    r = client.get("/api/register.html", params={"from": "2026-11-28", "to": "2026-11-28"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = r.text
    assert "गवाह उत्पादन रजिस्टर" in page and "/audit/register.css" in page
    assert row["seal_hash"][:12] in page and row["seal_hash"] in page  # short in the cell, full in the tooltip
    assert "Seal chain intact" in page
    assert "<script>" not in page  # nothing worker-supplied is rendered, and nothing here needs a script
    css = client.get("/audit/register.css")
    assert css.status_code == 200 and "@page" in css.text and "landscape" in css.text


def test_empty_register_says_so(clock):
    clock("2026-11-28 09:00:00")
    page = TestClient(app).get("/api/register.html", params={"from": "2026-10-01", "to": "2026-10-01"}).text
    assert "No records for these days." in page


def test_entries_sheet_and_formula_safety(clock):
    client = TestClient(app)
    clock("2026-11-28 10:15:00")
    entry = client.post("/api/entries", json={
        "station_id": "oven-line", "register_id": "production",
        "values": {"batch_no": 42, "machine": "Oven 1", "temperature_c": 182, "rejects": 1},
        "source": "typed", "transcript": '=HYPERLINK("http://evil","x")',
    })
    assert entry.status_code == 201, entry.text
    saved = entry.json()

    r = client.get("/api/rows.xlsx", params={"from": "2026-11-28", "to": "2026-11-28", "station": "all"})
    ws = sheet(r, "Entries")
    table = values(ws)
    header = table[0]
    assert len(table) == 2
    assert table[1][header.index("Register")] == "production"
    assert table[1][header.index("batch_no")] == 42
    assert table[1][header.index("Seal hash")] == saved["seal_hash"]
    cell = ws.cell(row=2, column=header.index("Spoken text") + 1)
    assert cell.data_type == "s" and cell.value.startswith("=HYPERLINK")
    about = dict(values(sheet(r, "About")))
    assert about["Register entries"] == 1

    page = client.get("/api/register.html", params={"from": "2026-11-28", "to": "2026-11-28", "station": "all"}).text
    assert "Register entries" in page and saved["seal_hash"][:12] in page


def test_exports_are_scoped_by_factory(clock):
    from tests.test_accounts import new_client, post, signup

    clock("2026-11-28 11:00:00")
    a, _, _ = signup(factory_name="Factory A")
    b, _, _ = signup(factory_name="Factory B")
    for client, station_id, station_name, batch in ((a, "line-a", "Line A", 101), (b, "line-b", "Line B", 202)):
        assert post(client, "/api/stations", {
            "id": station_id, "name": station_name,
            "machines": [{"name": "M1"}], "register_ids": ["production"],
        }).status_code == 201
        assert post(client, "/api/entries", {
            "station_id": station_id, "register_id": "production",
            "values": {"batch_no": batch, "machine": "M1", "temperature_c": 180, "rejects": 0},
            "source": "typed",
        }).status_code == 201

    span = {"from": "2026-11-28", "to": "2026-11-28"}
    ws_a = sheet(a.get("/api/rows.xlsx", params=span), "Entries")
    table_a = values(ws_a)
    assert [row[table_a[0].index("batch_no")] for row in table_a[1:]] == [101]
    assert a.get("/api/rows.xlsx", params={**span, "station": "line-b"}).status_code == 422

    html_b = b.get("/api/register.html", params={**span, "station": "line-b"}).text
    assert "Line B" in html_b and "202" in html_b and "line-a" not in html_b
    assert new_client().get("/api/rows.xlsx", params=span)  # default factory untouched

