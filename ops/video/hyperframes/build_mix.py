"""Rebuild the v5 mix for the 119.6 s cut: Show dial replaces the photo witness beat, Enterprise follows Ask."""
import json, sys
from pathlib import Path
sys.path.insert(0, r"C:\Users\GARV BANSAL\Documents\gawah-wt\integration\ops\video")
from audio import write_mix
HERE = Path(__file__).resolve().parent
V4 = HERE.parent / "v4-narrated"
old = json.loads((V4 / "main-A-paper.audio.json").read_text(encoding="utf-8"))["events"]
VO = V4 / "voiceover"
TOTAL = 119.6
starts = {"intro": 0, "live": 8, "confirm": 25, "review": 47, "ask": 59, "tamper": 82, "noise": 93, "architecture": 102, "tagline": 114}
events = [dict(e, role="original") for e in old[:3]]  # first worker line and Live read-back, unchanged
for k, t in starts.items():
    events.append(dict(file=str(VO / f"main-{k}.wav"), start=t, role="narrator"))
events.append(dict(file=str(HERE / "vo" / "showdial.wav"), start=34.3, role="narrator"))
events.append(dict(file=str(HERE / "vo" / "enterprise.wav"), start=73.4, role="narrator"))
write_mix(HERE / "project" / "assets" / "mix.wav", events, TOTAL)
(HERE / "mix-events.json").write_text(json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok", len(events))
