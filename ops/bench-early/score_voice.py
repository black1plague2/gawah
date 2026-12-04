"""Score results_voice.json -> prints tables (used to write REPORT.md)."""
import json, pathlib
H = pathlib.Path(__file__).parent
R = json.loads((H / "results_voice.json").read_text("utf-8"))["items"]
F = ["batch_no", "machine", "temperature_c", "rejects"]
def score(it, src):
    p = it["parsed"][src]; e = it["expected"]
    if it["group"] == "answer": return {"row": p["answer"] == e["answer"]}
    if it["group"] == "downtime": return None
    s = {f: p["fields"][f] == e[f] for f in F}
    if "followup" in e: s["ask"] = p["ask"] == e["followup"].replace("ask_", "")
    else: s["ask"] = p["status"] == "complete"
    s["row"] = all(s.values())
    return s
def agg(src, sets, groups=None):
    rows = [it for it in R if it["set"] in sets and it["group"] in (groups or {"normal","out_of_limit","missing_field","hinglish"})]
    res = [score(it, src) for it in rows]
    n = len(rows); out = {"n": n, "row": sum(r["row"] for r in res)}
    for f in F: out[f] = sum(r[f] for r in res)
    return out
if __name__ == "__main__":
    for src in ["oracle_script", "devanagari", "roman"]:
        for sets in (["quiet"], ["noisy"]):
            print(src, sets, agg(src, sets))
    for src in ["oracle_script", "devanagari", "roman"]:
        print("== ", src)
        for it in R:
            if it["group"] in ("downtime",): continue
            s = score(it, src); 
            if not s["row"]: print(it["set"], it["id"], it["model_output"]["roman"] if it["model_output"] else None, "|", it["model_output"]["devanagari"], "|", it["parsed"][src], "| exp", it["expected"])
