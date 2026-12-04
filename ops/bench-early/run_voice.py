"""Early voice baseline: transcribe each clip with gemini-3.8-flash (Vertex, ADC), then run the repo parser.
Usage: bolo-gemini\.venv\Scripts\python.exe run_voice.py [--refresh]
Cached transcripts are reused unless --refresh. Non-live model: a stand-in for Gemini Live."""
import json, sys, time, pathlib
HERE = pathlib.Path(__file__).parent
VOICE = HERE.parent / "voice"
REPO = pathlib.Path(r"C:\Users\GARV BANSAL\Documents\bolo-gemini")
OUT = HERE / "results_voice.json"
MODEL, PROJECT, LOCATION = "gemini-3.8-flash", "project-87422f42-5bfb-4827-875", "global"
sys.path.insert(0, str(REPO))
PROMPT = ("Transcribe the Hindi/Hinglish speech in this audio verbatim. Return JSON with two keys: "
          "'devanagari' (the speech in Devanagari script) and 'roman' (the same speech in Roman-script Hindi). "
          "Write numbers as spoken words, not digits. Do not add anything that was not said. "
          "If there is no speech return empty strings.")

def transcribe(client, types, wav):
    for attempt in range(2):
        try:
            r = client.models.generate_content(model=MODEL, contents=[
                types.Part.from_bytes(data=wav.read_bytes(), mime_type="audio/wav"), PROMPT],
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0))
            return json.loads(r.text), None
        except Exception as e:  # one retry only
            err = f"{type(e).__name__}: {str(e)[:300]}"
            if attempt == 0 and not any(k in err for k in ("401", "403", "PERMISSION", "UNAUTHENTICATED", "DefaultCredentials")):
                time.sleep(3); continue
            return None, err

def main():
    from server import config
    from server.domain import parser
    from google import genai
    from google.genai import types
    man = json.loads((VOICE / "manifest.json").read_text("utf-8"))["items"]
    old = {}
    if OUT.exists() and "--refresh" not in sys.argv:
        old = {(x["set"], x["id"]): x for x in json.loads(OUT.read_text("utf-8"))["items"]}
    client = genai.Client(vertexai=True, project=PROJECT, location=LOCATION)
    items = []
    for it in man:
        key = (it["set"], it["id"])
        tr = old.get(key, {}).get("model_output")
        err = None
        if tr is None:
            tr, err = transcribe(client, types, VOICE / it["wav"])
            if err and ("401" in err or "403" in err or "DefaultCredentials" in err):
                print("AUTH ERROR, stopping:", err); sys.exit(2)
        rec = dict(it, model_output=tr, error=err)
        rec["parsed"] = parse_all(parser, config, it, tr)
        items.append(rec)
        print(it["set"], it["id"], (tr or {}).get("roman"), err or "")
    OUT.write_text(json.dumps({"model": MODEL, "location": LOCATION, "items": items}, ensure_ascii=False, indent=1), "utf-8")

def parse_all(parser, config, it, tr):
    """Parser output for: the script text (oracle), the Devanagari transcript, the Roman transcript."""
    st = config.get_station(it["station"]) if it["station"] != "any" else None
    out = {}
    srcs = {"oracle_script": it["text"], "devanagari": (tr or {}).get("devanagari", ""), "roman": (tr or {}).get("roman", "")}
    for name, text in srcs.items():
        if it["group"] == "answer":
            out[name] = {"answer": parser.confirm(text, "hi")}
        elif it["group"] == "downtime":
            out[name] = {"note": "parser has no downtime path"}
        else:
            r = parser.parse(text, st, lang="hi")
            out[name] = {"status": r["status"], "fields": r["fields"], "ask": r["ask"], "flags": r["flags"],
                         "suggest": r["suggest"], "problems": r["problems"]}
    return out

if __name__ == "__main__":
    main()
