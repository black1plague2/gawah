"""Write compositions/captions.html from the measured narration caption timings in the v4 edit."""
import json, html
from pathlib import Path
HERE = Path(__file__).resolve().parent
edit = json.loads((HERE.parent / "v4-narrated" / "main-A-paper.edit.json").read_text(encoding="utf-8"))
# v5.1 timeline: the photo witness beat (34-47) is replaced by Show dial; Enterprise joins at 73; later beats move +9 s.
caps = []
for c in edit["captions"]:
    if c["role"] != "narration" or c["start"] >= 104.5 or 34 <= c["start"] < 47:
        continue
    d = 9 if c["start"] >= 73 else 0
    caps.append(dict(c, start=c["start"] + d, end=c["end"] + d))
caps += [
    dict(start=34.3, end=39.9, text="Show dial opens a live camera. Gemini watches only to help aim, and never says a number."),
    dict(start=39.9, end=44.26, text="A still is read on its own. The dial disagrees, so it goes to review."),
    dict(start=73.4, end=77.15, text="The same Ask Gawah agent also runs inside Gemini Enterprise."),
    dict(start=77.15, end=81.04, text="It calls read-only tools, and its figures match the register."),
]
caps.sort(key=lambda c: c["start"])
divs, js = [], []
for i, c in enumerate(caps):
    s, e = round(c["start"], 3), round(c["end"], 3)
    words = c["text"].split()
    spans = "".join(f'<span class="cw">{html.escape(w)}</span> ' for w in words)
    divs.append(f'    <div id="cap{i}" class="cap clip" data-start="{s}" data-duration="{round(e - s, 3)}"><div class="cin">{spans.strip()}</div></div>')
    # Words ink in across the line's time, weighted by length; the line arrives and leaves softly.
    total = sum(len(w) + 1 for w in words); acc = 0
    js.append(f'    tl.fromTo("#cap{i} .cin", {{ opacity: 0, y: 12, filter: "blur(6px)" }}, {{ opacity: 1, y: 0, filter: "blur(0px)", duration: 0.18, ease: "power3.out" }}, {s});')
    for j, w in enumerate(words):
        t = s + 0.05 + (e - s - 0.35) * acc / total; acc += len(w) + 1
        js.append(f'    tl.to("#cap{i} .cw:nth-child({j + 1})", {{ color: "#1d1b17", duration: 0.12 }}, {t:.3f});')
    js.append(f'    tl.to("#cap{i} .cin", {{ opacity: 0, filter: "blur(6px)", duration: 0.15, ease: "power2.in" }}, {round(e - 0.16, 3)});')
out = f'''<template>
  <style>
    #root {{ position: absolute; inset: 0; }}
    .cap {{ position: absolute; left: 0; right: 0; top: 952px; height: 90px; display: flex; justify-content: center; align-items: center; }}
    .cin {{ max-width: 1560px; padding: 12px 30px 14px; background: rgba(251,248,241,.94); border-left: 6px solid #b5301c; border-radius: 4px; box-shadow: 0 8px 22px rgba(40,30,10,.12); font: 500 34px/1.3 "Inter", sans-serif; color: #a0978a; text-align: center; }}
  </style>
  <div id="root" data-composition-id="captions" data-width="1920" data-height="1080">
{chr(10).join(divs)}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
{chr(10).join(js)}
    window.__timelines["captions"] = tl;
  </script>
</template>
'''
(HERE / "project" / "compositions" / "captions.html").write_text(out, encoding="utf-8")
print(len(caps), "caption lines")
