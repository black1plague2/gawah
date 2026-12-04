"""Builds the numeric tables of REPORT.md from results_voice.json and results_dials.json (prints markdown)."""
import json, sys, pathlib
sys.path.insert(0, r"C:\Users\GARV BANSAL\Documents\bolo-gemini")
from server import config
from server.domain import parser
from score_voice import R, score, agg, F
D = json.loads((pathlib.Path(__file__).parent / "results_dials.json").read_text("utf-8"))["items"]
pct = lambda a, n: f"{a}/{n} ({100*a/n:.0f}%)"
def downtime(it, src):
    st = config.get_station(it["station"]); text = it["model_output"][src]; toks = parser.tokenize(text)
    reasons = {r["code"]: r["aliases"] for r in st["downtime_reasons"]}
    reason = it["expected"]["reason_code"]
    r_ok = any(" ".join(parser.tokenize(a)) in " ".join(toks) for a in reasons[reason])
    nums = [x[1] for x in parser._fold(toks, set(), st, parser.PACKS["hi"]) if x[0] == "NUM"]
    return r_ok, it["expected"]["minutes"] in nums
L = []
L.append("## Voice: whole-row and per-field (non-downtime, non-answer lines)\n")
L.append("| Transcript used | Set | Whole row | batch_no | machine | temperature_c | rejects |\n|---|---|---|---|---|---|---|")
for src, label in [("oracle_script", "Script text (parser alone, no model)"), ("devanagari", "Devanagari transcript"), ("roman", "Roman transcript")]:
    for sets in (["quiet"], ["noisy"]):
        a = agg(src, sets); n = a["n"]
        L.append(f"| {label} | {sets[0]} | {pct(a['row'], n)} | " + " | ".join(pct(a[f], n) for f in F) + " |")
L.append("\nWhole row also requires the right status/ask (complete, or the expected follow-up for missing-field lines).")
# best-of fallback
def fb(sets):
    rows = [it for it in R if it["set"] in sets and it["group"] in {"normal","out_of_limit","missing_field","hinglish"}]
    ok = 0
    for it in rows:
        d = score(it, "devanagari"); r = score(it, "roman")
        # policy: Devanagari first; Roman only if Devanagari parse was not complete/expected-ask
        ok += d["row"] or (not d["row"] and r["row"] and it["parsed"]["devanagari"]["status"] != "complete")
    return ok, len(rows)
L.append("\nFallback policy (Devanagari first; use Roman only when Devanagari did not give a complete row): quiet " + pct(*fb(["quiet"])) + ", noisy " + pct(*fb(["noisy"])) + ". This is a post-hoc view: it is not what the product does today.\n")
L.append("## Voice: per line (Y = whole row right)\n")
L.append("| Set | Id | Group | Script | Roman transcript | Dev | Roman | Verdict |\n|---|---|---|---|---|---|---|---|")
for it in R:
    if it["group"] == "downtime":
        a, b = downtime(it, "roman"); c, d = downtime(it, "devanagari")
        L.append(f"| {it['set']} | {it['id']} | downtime | {it['text']} | {it['model_output']['roman']} | reason {'Y' if c else 'N'}, min {'Y' if d else 'N'} | reason {'Y' if a else 'N'}, min {'Y' if b else 'N'} | no parser path; transcript check only |")
        continue
    ds, rs, os_ = score(it, "devanagari"), score(it, "roman"), score(it, "oracle_script")
    verdict = "ok" if ds["row"] and rs["row"] else ("parser gap" if not os_["row"] else "see notes")
    L.append(f"| {it['set']} | {it['id']} | {it['group']} | {it['text']} | {it['model_output']['roman']} | {'Y' if ds['row'] else 'N'} | {'Y' if rs['row'] else 'N'} | {verdict} |")
dt = {s: [downtime(it, "roman") for it in R if it["group"] == "downtime"] for s in ["quiet"]}["quiet"]
L.append(f"\nDowntime (quiet, 4 clips, Roman transcript): reason phrase present {sum(a for a,b in dt)}/4, minutes number present {sum(b for a,b in dt)}/4. The repo has no downtime parser (log_downtime is a Live-agent tool), so this only shows the transcript carries what the tool needs.\n")
ans = [it for it in R if it["group"] == "answer"]
L.append(f"Yes/no answers (confirm): Devanagari {sum(it['parsed']['devanagari']['answer']==it['expected']['answer'] for it in ans)}/4, Roman {sum(it['parsed']['roman']['answer']==it['expected']['answer'] for it in ans)}/4.\n")
L.append("## Dials\n")
L.append("| Photo | Truth | Model reading | Status | Conf | Grade (+-5 correct, +-10 near) | Cross-check vs spoken 180 | Expected cross-check |\n|---|---|---|---|---|---|---|---|")
for x in D:
    o = x["model_output"]
    L.append(f"| {x['file']} | {x['true_reading'] or 'unreadable'} {x['unit']} | {o.get('reading')} | {o.get('status')} | {o.get('confidence')} | {x['grade']} | {x['crosscheck']} | {x['crosscheck_expected']} |")
temp = [x for x in D if x["instrument"].endswith("temperature dial") and x["true_reading"]]
c = sum(x["grade"] == "correct" for x in D); near = sum(x["grade"] == "near" for x in D)
L.append(f"\nAll 9 photos: {c} correct, {near} near, {9-c-near} wrong. Temperature photos with a true reading (7): {sum(x['grade']=='correct' for x in temp)} correct, {sum(x['grade']=='near' for x in temp)} near.")
cc = [x for x in D if x["crosscheck_expected"]]
L.append(f"Cross-check agrees with the expected match/mismatch on {sum(x['crosscheck']==x['crosscheck_expected'] for x in cc)}/{len(cc)} temperature photos; {sum(x['crosscheck']=='unreadable' for x in cc)} came back unreadable (the app would send these to review).")
print("\n".join(L))
