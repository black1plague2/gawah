"""Rebuild a believable day on a Gawah server over its public HTTP API.

The Cloud Run demo keeps data in /tmp, so after a scale-to-zero only the five
seed rows come back. Run this before recording or judging:

    python ops/tools/demo_seed.py https://<service-url>
    python ops/tools/demo_seed.py https://<service-url> --dial-mismatch dial.jpg --spoken 180
    python ops/tools/demo_seed.py https://<service-url> --dry-run

It uses only the public API (no database access), skips records whose batch
already exists today, and never creates reviews: the supervisor does that on
camera. It never calls any service other than the base URL you give it.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))

# station, batch, machine, temperature, rejects
# Batches 1-8: the seed rows are 9-13 and the spoken demo lines and samples use 14-17.
OVEN_NORMAL = [(1, "Oven 2", 180, 3), (2, "Oven 1", 175, 0), (3, "Oven 2", 183, 1),
               (4, "Oven 1", 178, 2), (5, "Oven 2", 186, 4), (6, "Oven 1", 172, 1)]
OVEN_TEMP_HIGH = (7, "Oven 1", 197, 2)     # above the 190 limit
OVEN_REJECTS_HIGH = (8, "Oven 2", 181, 8)  # above the limit of 5
MOULDING = [(31, "Machine 1", 215, 3), (32, "Machine 2", 224, 5), (33, "Machine 3", 208, 2)]
DIAL_BATCH = 22

# station, machine, minutes, reason_code
DOWNTIME = [("oven-line", "Oven 1", 25, "mould_change"), ("oven-line", "Oven 2", 40, "breakdown"),
            ("oven-line", "Oven 1", 15, "cleaning"),
            ("moulding-line", "Machine 2", 30, "no_material"), ("moulding-line", "Machine 3", 20, "power_cut")]


class Http:
    """Minimal stdlib client. Tests pass an object with the same request() method."""

    def __init__(self, base):
        self.base = base.rstrip("/")

    def request(self, method, path, json_body=None, multipart=None):
        data, headers = None, {}
        if json_body is not None:
            data, headers = json.dumps(json_body).encode(), {"Content-Type": "application/json"}
        elif multipart is not None:
            fields, (name, filename, content, mime) = multipart
            boundary = uuid.uuid4().hex
            parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                     for k, v in fields.items()]
            parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
                          f'Content-Type: {mime}\r\n\r\n').encode() + content + f"\r\n--{boundary}--\r\n".encode())
            data, headers = b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.status, json.loads(resp.read() or b"null")
        except urllib.error.HTTPError as exc:
            body = exc.read()
            try:
                return exc.code, json.loads(body)
            except ValueError:
                return exc.code, {"message": body[:200].decode("utf-8", "replace")}


def _mime(data):
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise SystemExit("The dial photo must be a JPEG, PNG or WebP file.")


def _is_today(created_at):
    when = datetime.fromisoformat(created_at.replace("Z", "+00:00")).astimezone(IST)
    return when.date() == datetime.now(IST).date()


def plan(args):
    """Ordered list of (kind, station_id, payload) the run would create."""
    items = []
    for batch, machine, temp, rej in OVEN_NORMAL + [OVEN_TEMP_HIGH, OVEN_REJECTS_HIGH]:
        items.append(("row", "oven-line", dict(batch_no=batch, machine=machine, temperature_c=temp, rejects=rej)))
    for batch, machine, temp, rej in MOULDING:
        items.append(("row", "moulding-line", dict(batch_no=batch, machine=machine, temperature_c=temp, rejects=rej)))
    for station, machine, minutes, reason in DOWNTIME:
        items.append(("downtime", station, dict(machine=machine, minutes=minutes, reason_code=reason)))
    return items


def run(http, args, out=print):
    items = plan(args)
    if args.dial_mismatch:
        out(f"Plan: dial photo check, then oven-line batch {DIAL_BATCH} with spoken {args.spoken} C")
    for kind, station, p in items:
        detail = {k: v for k, v in p.items()}
        out(f"Plan: {kind} {station} {detail}")
    if args.dry_run:
        out("Dry run: nothing was sent.")
        return 0

    status, rows = http.request("GET", "/api/rows?limit=200")
    if status != 200:
        out(f"Could not list rows (HTTP {status}); is the server up?")
        return 1
    have = {(r["station_id"], r["batch_no"]) for r in rows["rows"] if _is_today(r["created_at"])}
    made = skipped = 0

    if args.dial_mismatch:
        if ("oven-line", DIAL_BATCH) in have:
            out(f"Skip: oven-line batch {DIAL_BATCH} already exists today (dial record)")
            skipped += 1
        else:
            made += _dial_record(http, args, out)

    seen_dt = {}
    for kind, station, p in items:
        if kind == "row":
            if (station, p["batch_no"]) in have:
                out(f"Skip: {station} batch {p['batch_no']} already exists today")
                skipped += 1
                continue
            status, body = http.request("POST", "/api/rows", json_body={
                "station_id": station, "source": "typed", "transcript": "", **p})
            if status == 201:
                made += 1
                flags = [n for n, f in (("temp out of limit", body["temp_out_of_limit"]),
                                        ("rejects over limit", body["rejects_over_limit"])) if f]
                out(f"Row: {station} batch {p['batch_no']} saved" + (f" ({', '.join(flags)})" if flags else ""))
            else:
                out(f"Row: {station} batch {p['batch_no']} FAILED HTTP {status}: {body}")
        else:
            if station not in seen_dt:
                status, existing = http.request("GET", f"/api/downtime?station_id={station}")
                seen_dt[station] = {(d["machine"], d["reason_code"]) for d in existing} if status == 200 else set()
            if (p["machine"], p["reason_code"]) in seen_dt[station]:
                out(f"Skip: {station} downtime {p['machine']} {p['reason_code']} already exists today")
                skipped += 1
                continue
            status, body = http.request("POST", "/api/downtime", json_body={
                "station_id": station, "source": "typed", "transcript": "", **p})
            if status == 201:
                made += 1
                out(f"Downtime: {station} {p['machine']} {p['minutes']} min {p['reason_code']} saved")
            else:
                out(f"Downtime: {station} {p['reason_code']} FAILED HTTP {status}: {body}")

    out(f"Created {made}, skipped {skipped}.")
    status, seal = http.request("GET", "/api/seal/verify")
    if status == 200:
        out(f"Seal verify: ok={seal.get('ok')} checked={seal.get('checked')}")
        return 0 if seal.get("ok") else 1
    out(f"Seal verify failed: HTTP {status}")
    return 1


def _dial_record(http, args, out):
    path = Path(args.dial_mismatch)
    content = path.read_bytes()
    status, dial = http.request("POST", "/api/witness", multipart=(
        {"station_id": "oven-line"}, ("file", path.name, content, _mime(content))))
    if status != 200:
        out(f"Dial: photo check FAILED HTTP {status}: {dial}. No dial record created.")
        return 0
    out(f"Dial reading: {dial.get('reading')} C, legible={dial.get('legible')}")
    status, row = http.request("POST", "/api/rows", json_body={
        "station_id": "oven-line", "batch_no": DIAL_BATCH, "machine": "Oven 1", "temperature_c": args.spoken,
        "rejects": 2, "source": "typed", "transcript": "", "witness_id": dial["witness_id"]})
    if status != 201:
        out(f"Dial: saving the record FAILED HTTP {status}: {row}")
        return 0
    out(f"Dial record: spoken {args.spoken} C vs dial {row['witness_reading']} C, status {row['witness_status']}")
    if row["witness_status"] not in ("mismatch", "unreadable") or not row["needs_review"]:
        out(f"WARNING: this record is NOT in Needs review (status {row['witness_status']}). "
            "The dial and the spoken value agree; pick a different --spoken or photo.")
    else:
        out("This record is in Needs review.")
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("base", help="server base URL, e.g. http://127.0.0.1:8790")
    ap.add_argument("--dial-mismatch", metavar="JPG", help="dial photo to send to /api/witness")
    ap.add_argument("--spoken", type=int, help="spoken temperature for the dial record (needs --dial-mismatch)")
    ap.add_argument("--dry-run", action="store_true", help="print the plan, send nothing")
    args = ap.parse_args(argv)
    if bool(args.dial_mismatch) != (args.spoken is not None):
        ap.error("--dial-mismatch and --spoken go together")
    return run(Http(args.base), args)


if __name__ == "__main__":
    sys.exit(main())
