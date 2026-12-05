"""Cut the real Gawah recordings into one mp4 per output segment for the HyperFrames cut.

Uses the same source mapping as ops/video/narrated.py (source time + pane offset, speed = source/output),
so every frame shown is from the recorded app run. Writes project/assets/clips/<n>-<beat>.mp4 and clips.json.
"""
import json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V4 = HERE.parent / "v4-narrated"
FFMPEG = str(HERE.parent / "bin" / "ffmpeg.exe")
OUT = HERE / "project" / "assets" / "clips"
FPS = 30

edit = json.loads((V4 / "main-A-paper.edit.json").read_text(encoding="utf-8"))
recs = {False: json.loads((V4 / "recording-official" / "timeline.json").read_text(encoding="utf-8")),
        True: json.loads((V4 / "recording-tamper" / "timeline.json").read_text(encoding="utf-8"))}
recdirs = {False: V4 / "recording-official", True: V4 / "recording-tamper"}


def raw_for(local, pane):
    p = Path(recs[local]["videos"][pane])
    if p.exists():
        return p
    found = list((recdirs[local] / "raw" / pane).glob("*.webm")) or list((recdirs[local] / "raw").glob("*.webm"))
    return found[0]


OUT.mkdir(parents=True, exist_ok=True)
manifest = []
for i, s in enumerate(edit["segments"]):
    if s["phase"] == "graphics":
        continue
    local = bool(s.get("local"))
    # The v4 freeze for the read-back (source 21.37) already shows "Save ho gaya". Freeze on the
    # frame with the read-back question and the Haan/Nahi buttons instead, so nothing looks saved early.
    if s["beat"] == "live" and s.get("freeze"):
        s = dict(s, source_start=21.07, source_end=21.12)
    pane = s["pane"]
    size = (390, 1200) if pane == "op" else (1280, 800)
    off = recs[local].get("offsets", {}).get(pane, 0)
    a = s["source_start"] + off
    outlen = s["end"] - s["start"]
    srclen = s["source_end"] - s["source_start"]
    name = f"{i:02d}-{s['beat']}-{s['phase']}.mp4"
    if s.get("freeze"):
        vf = f"scale={size[0]}:{size[1]},fps={FPS},tpad=stop_mode=clone:stop_duration={outlen + 1}"
        limit = ["-t", "0.06"]
    else:
        speed = srclen / outlen
        vf = f"setpts=(PTS-STARTPTS)/{speed:.9f},scale={size[0]}:{size[1]},fps={FPS},tpad=stop_mode=clone:stop_duration=2"
        limit = ["-t", f"{srclen + .2:.4f}"]
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{a:.4f}", *limit, "-i", str(raw_for(local, pane)),
           "-vf", vf, "-t", f"{outlen:.4f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
           "-g", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT / name)]
    subprocess.run(cmd, check=True)
    manifest.append({"file": f"assets/clips/{name}", "beat": s["beat"], "phase": s["phase"], "pane": pane,
                     "start": round(s["start"], 3), "duration": round(outlen, 3), "local": local,
                     "speed": round(srclen / outlen, 3) if not s.get("freeze") else 0})
    print(name, round(outlen, 2), file=sys.stderr)

(HERE / "clips.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
print(len(manifest), "clips")
