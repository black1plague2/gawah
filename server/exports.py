"""Excel (.xlsx) and printable-register builders for the pilot. The HTTP routes live in api/routes_export.py.

Both read the same records, for whole Asia/Kolkata days, oldest first, optionally for one station, and both carry each
record's seal hash so a printed or exported line can be matched against /api/seal/verify. Demo seed rows are left out
unless asked for. Wording: a production record, never "FSSAI-compliant"."""
import html
import io
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import config
from .registers import schema as register_schema
from .registers import store as register_store
from .store import db, events, reviews, seal
from .tenancy import DEFAULT_FACTORY

# (header, key, width). Keys starting "review_" come from the attached review; the rest are row columns.
ROW_COLUMNS = [
    ("ID", "id", 7), ("Date and time (IST)", "created_at", 20), ("Station", "station_name", 18),
    ("Operator", "operator", 16), ("Batch no", "batch_no", 10), ("Machine", "machine", 14),
    ("Temperature (°C)", "temperature_c", 15), ("Rejects", "rejects", 9),
    ("Temperature out of limit", "temp_out_of_limit", 15), ("Rejects over limit", "rejects_over_limit", 13),
    ("Dial reading (°C)", "witness_reading", 14), ("Dial check", "witness_status", 12),
    ("Needs review", "needs_review", 12), ("Review decision", "review_decision", 16), ("Reviewer", "review_reviewer", 16),
    ("Reviewed temperature (°C)", "review_temperature_c", 15), ("Source", "source", 9),
    ("Spoken text", "transcript", 40), ("Photo SHA-256", "photo_sha256", 66), ("Seal hash", "seal_hash", 66),
    ("Previous seal hash", "prev_hash", 66)]
DOWNTIME_COLUMNS = [
    ("ID", "id", 7), ("Date and time (IST)", "created_at", 20), ("Station", "station_id", 14),
    ("Machine", "machine", 14), ("Minutes", "minutes", 9), ("Reason", "reason_code", 16), ("Source", "source", 9),
    ("Spoken text", "transcript", 40), ("Seal hash", "seal_hash", 66), ("Previous seal hash", "prev_hash", 66)]
MAX_EXPORT_ENTRIES = 100_000
# The Entries sheet follows A's ENTRY_COLUMNS order: each stored column becomes a sheet column, `values_json` becomes one
# column per register field (after the fixed ones), `flags_json` and `witness_json` become readable text columns, and
# the factory and the idempotency key (internal) are left out.
ENTRY_HEADERS = {"register_id": ("Register", 18), "register_version": ("Version", 9), "station_id": ("Station", 16),
                 "worker_id": ("Worker", 14), "flags_json": ("Rules broken", 22), "witness_json": ("Dial checks", 30),
                 "status": ("Status", 13), "source": ("Source", 9), "transcript": ("Spoken text", 40),
                 "client_created_at": ("Made on the phone at (UTC)", 22), "created_at": ("Date and time (IST)", 20),
                 "prev_hash": ("Previous seal hash", 66), "seal_hash": ("Seal hash", 66)}
ENTRY_KEYS = {"flags_json": "flags_text", "witness_json": "witness_text", "status": "status_label"}
ENTRY_SKIP = {"factory_id", "idempotency_key"}


def entry_columns(value_keys: list[str]) -> list[tuple]:
    """(header, key, width) for the Entries sheet: ID first, then the stored columns in ENTRY_COLUMNS order, with the
    register's own fields in the place of `values_json`."""
    columns = [("ID", "id", 7)]
    for name in register_schema.ENTRY_COLUMNS:
        if name in ENTRY_SKIP:
            continue
        if name == "values_json":
            columns += [(k, f"v:{k}", 14) for k in value_keys]
        else:
            header, width = ENTRY_HEADERS[name]
            columns.append((header, ENTRY_KEYS.get(name, name), width))
    return columns


YES_NO = {"temp_out_of_limit", "rejects_over_limit", "needs_review"}
INK = Font(name="Calibri", size=11)
HEADER_FONT = Font(name="Calibri", size=11, bold=True)
HEADER_FILL = PatternFill("solid", fgColor="EDE9DF")  # paper
RULE = Border(bottom=Side(style="thin", color="1A1A1A"))


class UnknownStation(ValueError):
    pass


def resolve_station(station_id: str | None, factory_id: str = DEFAULT_FACTORY) -> str | None:
    """None means every station. An id this factory does not know raises UnknownStation. No id at all means the
    default factory's first station (as before); another factory has no such station, so it means every station."""
    if station_id in (None, ""):
        return config.STATION["id"] if factory_id == DEFAULT_FACTORY else None
    if station_id == "all":
        return None
    if register_store.get_station(factory_id, station_id) is None:
        raise UnknownStation(station_id)
    return station_id


def collect(first: date, last: date, station_id: str | None, include_seed: bool = False,
            factory_id: str = DEFAULT_FACTORY) -> dict:
    """Rows (with their review attached), downtime and register entries for the days first to last, all from one
    factory. Entries are not tied to the legacy first-station default: they follow `station_id` when one is given."""
    start, end = events.day_bounds(first, last)
    where, params = "factory_id = ? AND created_at >= ? AND created_at < ?", [factory_id, start, end]
    if station_id:
        where += " AND station_id = ?"
        params.append(station_id)
    rows = db.query(f"SELECT * FROM rows WHERE {where} ORDER BY id", tuple(params))
    seed_hidden = 0
    if not include_seed:
        kept = [r for r in rows if r["source"] != "seed"]
        seed_hidden, rows = len(rows) - len(kept), kept
    for r in rows:
        for name in YES_NO:
            r[name] = bool(r[name])
    rows = reviews.attach(rows)
    for r in rows:
        review = r.get("review") or {}
        r["review_decision"], r["review_reviewer"] = review.get("decision"), review.get("reviewer")
        r["review_temperature_c"] = review.get("temperature_c")
    downtime = db.query(f"SELECT * FROM downtime WHERE {where} ORDER BY id", tuple(params))
    entries = list(reversed(register_store.list_entries(factory_id, station_id=station_id, first=first, last=last,
                                                        limit=MAX_EXPORT_ENTRIES)))
    for e in entries:
        e["status_label"] = "Needs review" if e["status"] == "needs_review" else "Saved"
    return {"rows": rows, "downtime": downtime, "entries": entries, "seed_hidden": seed_hidden, "first": first,
            "last": last, "station": station_id, "factory_id": factory_id}


def _station_label(station_id: str | None, factory_id: str = DEFAULT_FACTORY) -> str:
    if station_id is None:
        return "All stations"
    station = register_store.get_station(factory_id, station_id) or config.get_station(station_id)
    return station["name"] if station else station_id


def _seal_line(factory_id: str = DEFAULT_FACTORY) -> dict:
    try:
        verdict = seal.verify(factory_id)
        return {"ok": verdict.ok, "checked": verdict.checked, "broken_at": verdict.broken_at,
                "broken_kind": verdict.broken_kind}
    except Exception:  # the export is still useful if the check itself cannot run
        return {"ok": None, "checked": 0, "broken_at": None, "broken_kind": None}


def _seal_text(verdict: dict) -> str:
    if verdict["ok"] is None:
        return "Seal check could not run"
    if verdict["ok"]:
        return f"Seal chain intact ({verdict['checked']} records checked)"
    return f"SEAL CHAIN BROKEN at {verdict['broken_kind']} {verdict['broken_at']}"


def _cell(column_key: str, value):
    if value is None:
        return None
    if column_key == "created_at":
        return datetime.fromisoformat(events.to_ist(value)).replace(tzinfo=None)  # IST wall-clock time
    if column_key in YES_NO:
        return "Yes" if value else "No"
    return value


def _write_sheet(sheet, columns, records):
    sheet.append([header for header, _, _ in columns])
    for record in records:
        sheet.append([_cell(key, record.get(key)) for _, key, _ in columns])
    for index, (_, key, width) in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
        head = sheet.cell(row=1, column=index)
        head.font, head.fill, head.border = HEADER_FONT, HEADER_FILL, RULE
        head.alignment = Alignment(wrap_text=True, vertical="center")
        for r in range(2, sheet.max_row + 1):
            cell = sheet.cell(row=r, column=index)
            cell.font = INK
            if isinstance(cell.value, str):
                cell.data_type = "s"  # worker speech must never run as a formula: "=1+1" stays text
            elif isinstance(cell.value, datetime):
                cell.number_format = "dd-mmm-yyyy hh:mm:ss"
    sheet.freeze_panes = "A2"
    sheet.row_dimensions[1].height = 32
    if sheet.max_row >= 1:
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{max(sheet.max_row, 1)}"


def entry_value_keys(entries: list[dict]) -> list[str]:
    """Every value key used by these entries, in the order first seen, so each register field gets its own column."""
    keys: dict[str, None] = {}
    for e in entries:
        for key in e["values"]:
            keys.setdefault(key, None)
    return list(keys)


def entry_records(entries: list[dict], keys: list[str]) -> list[dict]:
    """Flat dicts for the Entries sheet: the fixed columns, then `v:<key>` for each register field."""
    flat = []
    for e in entries:
        dial = "; ".join(f"{k}: {w.get('reading')} ({w.get('status')})" for k, w in e["witness"].items())
        record = {**e, "flags_text": ", ".join(e["flags"]), "witness_text": dial,
                  **{f"v:{k}": _plain(e["values"].get(k)) for k in keys}}
        flat.append(record)
    return flat


def _plain(value):
    """A cell value: numbers and text as they are; yes/no as Yes/No; a list or object as JSON text."""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (int, float, str)) or value is None:
        return value
    import json
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def build_xlsx(data: dict) -> bytes:
    verdict = _seal_line(data.get("factory_id", DEFAULT_FACTORY))
    book = Workbook()
    records = book.active
    records.title = "Records"
    _write_sheet(records, ROW_COLUMNS, data["rows"])
    downtime = book.create_sheet("Downtime")
    _write_sheet(downtime, DOWNTIME_COLUMNS, data["downtime"])
    keys = entry_value_keys(data["entries"])
    entry_sheet = book.create_sheet("Entries")
    _write_sheet(entry_sheet, entry_columns(keys), entry_records(data["entries"], keys))
    about = book.create_sheet("About")
    lines = [("Gawah production register", ""),
             ("Station", _station_label(data["station"], data.get("factory_id", DEFAULT_FACTORY))),
             ("From", data["first"].isoformat()), ("To", data["last"].isoformat()),
             ("Records", len(data["rows"])), ("Downtime entries", len(data["downtime"])),
             ("Register entries", len(data["entries"])),
             ("Demo seed rows left out", data["seed_hidden"]),
             ("Seal check at export time", _seal_text(verdict)),
             ("Exported at (IST)", events.to_ist(db.iso(db.now()))),
             ("Note", "A production record. Match the seal hash of any line against /api/seal/verify. "
                      "This is not a compliance certificate.")]
    for label, value in lines:
        about.append([label, value])
    about.column_dimensions["A"].width = 28
    about.column_dimensions["B"].width = 90
    for r in about.iter_rows():
        r[0].font = HEADER_FONT
        for cell in r:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def xlsx_name(data: dict) -> str:
    station = data["station"] or "all-stations"
    return f"gawah-{station}-{data['first'].isoformat()}-to-{data['last'].isoformat()}.xlsx"


# ---- printable register (print-CSS HTML; the browser's Print dialog makes the PDF) ----

def _esc(value) -> str:
    return html.escape("" if value is None else str(value))


def build_register_html(data: dict) -> str:
    verdict = _seal_line(data.get("factory_id", DEFAULT_FACTORY))
    flag_words = {"temp_out_of_limit": "Temp", "rejects_over_limit": "Rejects"}
    body = []
    for n, r in enumerate(data["rows"], start=1):
        flags = ", ".join(word for key, word in flag_words.items() if r[key]) or "—"
        reviewed = r.get("review_decision") or ("Waiting" if r["needs_review"] else "—")
        seal_short = (r["seal_hash"] or "")[:12]
        body.append(
            "<tr>" + "".join(f"<td>{_esc(v)}</td>" for v in (
                n, events.to_ist(r["created_at"])[:16].replace("T", " "), r["station_name"], r["operator"],
                r["batch_no"], r["machine"], r["temperature_c"], r["rejects"], flags, reviewed))
            + f'<td class="seal" title="{_esc(r["seal_hash"])}">{_esc(seal_short)}</td></tr>')
    empty = '<tr><td colspan="11" class="empty">No records for these days.</td></tr>' if not body and not data["entries"] else ""
    entry_body = []
    for n, e in enumerate(data["entries"], start=1):
        shown = "; ".join(f"{k}: {_plain(v)}" for k, v in e["values"].items())
        entry_body.append(
            "<tr>" + "".join(f"<td>{_esc(v)}</td>" for v in (
                n, events.to_ist(e["created_at"])[:16].replace("T", " "), e["register_id"], e["station_id"],
                e["worker_id"] or "—", shown, e["status_label"]))
            + f'<td class="seal" title="{_esc(e["seal_hash"])}">{_esc((e["seal_hash"] or "")[:12])}</td></tr>')
    entries_html = ""
    if entry_body:
        entries_html = ("<h2>Register entries</h2><table><thead><tr><th>#</th><th>Time (IST)</th><th>Register</th>"
                        "<th>Station</th><th>Worker</th><th>Values</th><th>Status</th><th>Seal</th></tr></thead><tbody>"
                        + "".join(entry_body) + "</tbody></table>")
    span = (data["first"].isoformat() if data["first"] == data["last"]
            else f'{data["first"].isoformat()} to {data["last"].isoformat()}')
    seal_class = "ok" if verdict["ok"] else "bad"
    return f"""<!doctype html>
<html lang="hi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>गवाह उत्पादन रजिस्टर · Production register · {_esc(span)}</title>
<link rel="stylesheet" href="/shared/tokens.css">
<link rel="stylesheet" href="/audit/register.css">
</head>
<body>
<header>
  <h1>गवाह उत्पादन रजिस्टर <span>Production register</span></h1>
  <p>{_esc(_station_label(data["station"], data.get("factory_id", DEFAULT_FACTORY)))} · {_esc(span)} · {len(data["rows"]) + len(data["entries"])} records</p>
  <p class="seal-line {seal_class}">{_esc(_seal_text(verdict))}</p>
  <p class="noprint">Press Ctrl+P (or Share, then Print) and choose Save as PDF or a printer. Landscape A4.</p>
</header>
<table>
<thead><tr><th>#</th><th>Time (IST)</th><th>Station</th><th>Operator</th><th>Batch</th><th>Machine</th>
<th>Temp °C</th><th>Rejects</th><th>Flags</th><th>Review</th><th>Seal</th></tr></thead>
<tbody>
{chr(10).join(body)}{empty}
</tbody>
</table>
{entries_html}
<footer>
  <div class="sign">Supervisor signature<br><br>__________________________</div>
  <div class="sign">Date<br><br>__________________</div>
  <p>The seal column is the first 12 characters of each record's SHA-256 seal. Hover, or use the Excel export, for the
  full value. A production record, not a compliance certificate. Printed {_esc(events.to_ist(db.iso(db.now()))[:16].replace("T", " "))} IST.</p>
</footer>
</body>
</html>
"""
