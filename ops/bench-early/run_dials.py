"""Early dial baseline with gemini-3.8-flash (Vertex, ADC). Usage: ...\.venv\Scripts\python.exe run_dials.py [--refresh]
Output shape follows the repo's WitnessResult idea (reading, unit, legible, reason) plus confidence."""
import csv, json, sys, time, pathlib
HERE = pathlib.Path(__file__).parent
DIALS = HERE.parent / "voice" / "dials"
OUT = HERE / "results_dials.json"
MODEL, PROJECT, LOCATION = "gemini-3.8-flash", "project-87422f42-5bfb-4827-875", "global"
SPOKEN = 180  # the cross-check: what the operator said aloud
PROMPT = ("This photo shows a temperature dial or gauge on a machine. Read the value at the fixed marker; "
          "interpolate between printed marks if the setting is between them. If the instrument is covered, blurred "
          "beyond use or otherwise cannot be read reliably, say unreadable instead of guessing. "
          "Return JSON: {\"status\": \"readable\"|\"unreadable\", \"reading\": number|null, \"unit\": string, "
          "\"confidence\": number 0-1, \"note\": short string}.")

def main():
    from google import genai
    from google.genai import types
    old = {}
    if OUT.exists() and "--refresh" not in sys.argv:
        old = {x["file"]: x for x in json.loads(OUT.read_text("utf-8"))["items"]}
    client = genai.Client(vertexai=True, project=PROJECT, location=LOCATION)
    items = []
    for row in csv.DictReader((DIALS / "dials.csv").open(encoding="utf-8")):
        f = row["file"]
        out, err = old.get(f, {}).get("model_output"), None
        if out is None:
            for attempt in range(2):
                try:
                    r = client.models.generate_content(model=MODEL, contents=[
                        types.Part.from_bytes(data=(DIALS / f).read_bytes(), mime_type="image/jpeg"), PROMPT],
                        config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0))
                    out = json.loads(r.text); err = None; break
                except Exception as e:
                    err = f"{type(e).__name__}: {str(e)[:300]}"
                    if attempt == 0 and not any(k in err for k in ("401", "403", "PERMISSION", "UNAUTHENTICATED")): time.sleep(3); continue
                    break
            if err and ("401" in err or "403" in err or "UNAUTH" in err):
                print("AUTH ERROR, stopping:", err); sys.exit(2)
        truth = float(row["true_reading"]) if row["true_reading"] else None
        read = out.get("reading") if out else None
        status = out.get("status") if out else None
        if truth is None:
            grade = "correct" if status == "unreadable" else "wrong (read a covered dial)"
        elif status != "readable" or read is None:
            grade = "wrong (said unreadable)"
        else:
            d = abs(float(read) - truth)
            grade = "correct" if d <= 5 else "near" if d <= 10 else "wrong"
        cross = None
        if row["instrument"].endswith("temperature dial"):
            cross = "unreadable" if status != "readable" or read is None else ("match" if abs(float(read) - SPOKEN) <= 5 else "mismatch")
        true_cross = None if truth is None or not row["instrument"].endswith("temperature dial") else ("match" if abs(truth - SPOKEN) <= 5 else "mismatch")
        items.append(dict(row, model_output=out, error=err, grade=grade, crosscheck=cross, crosscheck_expected=true_cross))
        print(f, truth, out, grade, cross)
    OUT.write_text(json.dumps({"model": MODEL, "spoken": SPOKEN, "items": items}, ensure_ascii=False, indent=1), "utf-8")

if __name__ == "__main__":
    main()
