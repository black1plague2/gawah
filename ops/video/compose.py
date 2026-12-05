"""Turn a recording (record.py) and ops/video/beats.json into the finished MP4s.

    python ops/video/compose.py ops/video/out/run1 --variant classic --out <file.mp4>
    python ops/video/compose.py ops/video/out/run1 --all --outdir <folder>

Pipeline (all local, only ffmpeg from imageio-ffmpeg and Playwright's Chromium):
  1. the three page recordings are aligned on the shared clock and re-timed to 25 fps;
  2. every shot in beats.json is cut from them, laid out on paper (one, two or three panes) and
     moved by a slow eased camera (ffmpeg zoompan);
  3. the shots are joined with short fades;
  4. captions, draw-in callouts, the pane-swap panel and the title and end cards are drawn
     as HTML/CSS (overlay.html), captured frame by frame as transparent PNGs, and laid over.
Edit text, cuts and timing in beats.json; nothing here needs changing for that.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
FPS = 25
SS = 1.5  # the laid-out scene is drawn 1.5x larger than the frame so zooms stay sharp
PAPER, INK = "#F5F3EC", "#14171A"
SRC = {"op": (390, 1200), "dash": (1280, 800), "reg": (1280, 800)}


def sh(cmd, quiet=True):
    cmd = [str(c) for c in cmd]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit("ffmpeg failed:\n" + " ".join(cmd[:12]) + " ...\n" + r.stderr[-1800:])
    return r


# ---------------------------------------------------------------- layouts
def pane(x, y, w, kind):
    sw, shh = SRC[kind]
    return dict(x=x, y=y, w=w, h=w * shh / sw, kind=kind)


def make_layouts():
    L = {}
    L["sbs"] = dict(W=1920, H=1080, panes=dict(op=pane(88, 30, 292, "op"), right=pane(470, 61, 1370, "dash")),
                    rings=dict(op=(34, 12), right=(10, 3)))
    L["tri"] = dict(W=1920, H=1080, panes=dict(op=pane(70, 100, 266, "op"), dash=pane(410, 170, 740, "dash"), reg=pane(1180, 170, 700, "reg")),
                    rings=dict(op=(26, 8), dash=(8, 3), reg=(8, 3)),
                    labels=dict(op="Operator · phone", dash="Dashboard", reg="Register"))
    L["phone"] = dict(W=1920, H=1080, panes=dict(op=pane(815, 20, 290, "op")), rings=dict(op=(34, 12)))
    L["wide"] = dict(W=1920, H=1080, panes=dict(right=pane(96, 0, 1728, "dash")), rings=dict(right=(0, 0)))
    L["vphone"] = dict(W=1080, H=1920, panes=dict(op=pane(330, 70, 420, "op")), rings=dict(op=(40, 14)))
    L["vwide"] = dict(W=1080, H=1920, panes=dict(right=pane(14, 330, 1052, "dash")), rings=dict(right=(10, 3)))
    return L


LAYOUTS = make_layouts()


def render_chrome(layout_name, outdir):
    """bg.png (paper) and fg.png (rings that round the pane corners), at SS x scene size."""
    lay = LAYOUTS[layout_name]
    bg, fg = outdir / f"bg_{layout_name}.png", outdir / f"fg_{layout_name}.png"
    if bg.exists() and fg.exists():
        return bg, fg
    W, H = lay["W"], lay["H"]
    labels = lay.get("labels", {})
    rings = []
    for key, p in lay["panes"].items():
        rad, spread = lay["rings"][key]
        rings.append(f'<div style="position:absolute;left:{p["x"]}px;top:{p["y"]}px;width:{p["w"]}px;height:{p["h"]}px;border-radius:{rad}px;box-shadow:0 0 0 {spread}px {INK}"></div>')
    tags = "".join(f'<div style="position:absolute;left:{lay["panes"][k]["x"]}px;top:{lay["panes"][k]["y"]-52}px;font:700 28px Mukta;letter-spacing:.08em;color:#4A4F57">{v}</div>' for k, v in labels.items())
    tmp_html = HERE / f"_chrome_{os.getpid()}.html"
    css = "@font-face{font-family:Mukta;font-weight:700;src:url(../../web/shared/fonts/mukta-700.woff2)}html,body{margin:0}"
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport=dict(width=W, height=H), device_scale_factor=SS)
        for path, html, transparent in ((bg, f"<body style='background:{PAPER};width:{W}px;height:{H}px;position:relative'>{tags}</body>", False),
                                        (fg, f"<body style='background:transparent;width:{W}px;height:{H}px;position:relative;overflow:hidden'>{''.join(rings)}</body>", True)):
            tmp_html.write_text(f"<style>{css}</style>{html}", encoding="utf-8")
            pg.goto(tmp_html.as_uri())
            pg.evaluate("document.fonts.ready")
            pg.wait_for_timeout(250)
            pg.screenshot(path=str(path), omit_background=transparent)
        b.close()
    tmp_html.unlink()
    return bg, fg


# ---------------------------------------------------------------- time and camera
class Rec:
    def __init__(self, run):
        self.dir = Path(run)
        self.tl = json.loads((self.dir / "timeline.json").read_text())
        self.marks, self.rects = self.tl["marks"], self.tl["rects"]
        self.texts = self.tl.get("texts", {})

    def t(self, expr):
        if isinstance(expr, (int, float)):
            return float(expr)
        m = re.fullmatch(r"([A-Za-z0-9_]+)\s*([+-]\s*[0-9.]+)?", expr.strip())
        if not m or m.group(1) not in self.marks:
            sys.exit(f"unknown mark in beats.json: {expr!r}")
        return self.marks[m.group(1)] + (float(m.group(2).replace(" ", "")) if m.group(2) else 0)


def ease(p):
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


class Camera:
    """Piecewise eased moves of (zoom, centre x, centre y) over one shot, in shot time."""

    def __init__(self, W, H, moves):
        self.W, self.H = W, H
        self.segs = []
        cur = (1.0, W / 2, H / 2)
        for m in sorted(moves, key=lambda m: m["at"]):
            to = (m["z"], m["cx"], m["cy"])
            self.segs.append((m["at"], m["at"] + m.get("dur", 0.9), cur, to))
            cur = to
        self.init = (1.0, W / 2, H / 2)

    def at(self, t):
        v = self.init
        for t0, t1, a, b in self.segs:
            if t < t0:
                return v
            p = ease((t - t0) / (t1 - t0))
            v = tuple(a[i] + (b[i] - a[i]) * p for i in range(3))
            if t < t1:
                return v
        return v

    def expr(self, idx):
        e = f"{self.init[idx]:.4f}"
        if self.segs:
            e = f"{self.segs[-1][3][idx]:.4f}"
            for t0, t1, a, b in reversed(self.segs):
                e = (f"if(lt(on/{FPS},{t1:.4f}),{a[idx]:.4f}+({b[idx]:.4f}-({a[idx]:.4f}))*(1-pow(1-max(0,(on/{FPS}-{t0:.4f})/{t1 - t0:.4f}),3)),{e})")
        return e


def content_bounds(lay, m=14):
    """Union of the panes: the camera window must stay inside it so no bare paper shows."""
    ps = list(lay["panes"].values())
    if not ps:
        return 0, 0, lay["W"], lay["H"]
    x0 = max(0, min(p["x"] for p in ps) - m)
    y0 = max(0, min(p["y"] for p in ps) - m)
    x1 = min(lay["W"], max(p["x"] + p["w"] for p in ps) + m)
    y1 = min(lay["H"], max(p["y"] + p["h"] * SRC_RATIO(p) for p in ps) + m)
    return x0, y0, x1, y1


def SRC_RATIO(p):
    return 1.0


def focus(lay, region, maxz=2.0, pad=1.18, minz=1.0, dx=0, dy=0):
    """Camera target (z, cx, cy) that frames a scene-space rectangle (x, y, w, h),
    centred on it, with the window clamped inside the panes' bounds (never bare paper)."""
    x, y, w, h = region
    W, H = lay["W"], lay["H"]
    bx0, by0, bx1, by1 = content_bounds(lay)
    zfit = min(1.25, max(W / (bx1 - bx0), H / (by1 - by0))) if W > H else 1.0
    z = max(minz, zfit, min(maxz, W / (w * pad), H / (h * pad)))
    hw, hh = W / (2 * z), H / (2 * z)
    def clamp(c, lo, hi, half):
        if hi - lo <= 2 * half:
            return (lo + hi) / 2
        return min(max(c, lo + half), hi - half)
    cx = clamp(x + w / 2 + dx, bx0, bx1, hw)
    cy = clamp(y + h / 2 + dy, by0, by1, hh)
    return z, cx, cy


def to_scene(lay, pane_key, rect):
    p = lay["panes"][pane_key]
    sw, sh_ = SRC[p["kind"]]
    # only the part of the element that is on the recorded screen can be pointed at
    x0, y0 = max(rect["x"], 0), max(rect["y"], 0)
    rect = dict(x=x0, y=y0, w=max(8, min(rect["x"] + rect["w"], sw) - x0), h=max(8, min(rect["y"] + rect["h"], sh_) - y0))
    s = p["w"] / sw
    return (p["x"] + rect["x"] * s, p["y"] + rect["y"] * s, rect["w"] * s, rect["h"] * s)


def pane_key_for(lay, src_pane, shot):
    if src_pane == "op":
        return "op"
    return "right" if "right" in lay["panes"] else src_pane


# ---------------------------------------------------------------- sync + shots
def sync_panes(rec, work, total):
    """Aligned, constant 25 fps copies of the three recordings, starting at shared-clock zero."""
    out = {}
    for name, raw in rec.tl["videos"].items():
        dst = work / f"sync_{name}.mp4"
        if not dst.exists():
            off = rec.tl["offsets"][name]
            w, h = SRC[name]  # the page sits in the top-left corner of the raw frame at 1x
            sh([FFMPEG, "-y", "-ss", f"{off:.3f}", "-i", raw, "-vf", f"crop={w}:{h}:0:0,fps={FPS},tpad=stop_mode=clone:stop_duration=30", "-t", f"{total:.2f}",
                "-c:v", "libx264", "-crf", "13", "-preset", "veryfast", "-pix_fmt", "yuv420p", dst])
        out[name] = dst
    return out


def build_shot(rec, spec, shot, idx, sync, chrome, work):
    lay = LAYOUTS[shot["layout"]]
    W, H = lay["W"], lay["H"]
    a = rec.t(shot["a"])
    speed = shot.get("speed", 1.0)
    if shot.get("freeze"):
        out_dur = shot["freeze"]
        src_len = 0.2
    else:
        src_len = rec.t(shot["b"]) - a
        if shot.get("fit"):  # "fit": N plays the stretch back so it lasts N seconds (waits are sped up this way)
            speed = src_len / shot["fit"]
        out_dur = src_len / speed
    moves = []
    cam_spec = shot.get("camera", [])
    if shot["layout"] == "tri" and not shot.get("camera_manual"):
        cam_spec = auto_active(shot, lay, W, H, lambda v: v if isinstance(v, (int, float)) else (rec.t(v) - a) / speed)[1]
    for m in cam_spec:
        to = m["to"]
        if "focus" in to:
            f = to["focus"]
            if f in lay["panes"]:
                p = lay["panes"][f]; region = (p["x"], p["y"], p["w"], p["h"])
            else:
                r = rec.rects[f]
                region = to_scene(lay, pane_key_for(lay, r["pane"], shot), r)
            z, cx, cy = focus(lay, region, to.get("maxz", 2.0), to.get("pad", 1.18), to.get("minz", 1.0), to.get("dx", 0), to.get("dy", 0))
        elif "reset" in to:
            z, cx, cy = 1.0, W / 2, H / 2
        else:
            z, cx, cy = to["z"], to["cx"], to["cy"]
        moves.append(dict(at=m["at"], dur=m.get("dur", 0.9), z=z, cx=cx, cy=cy))
    cam = Camera(W, H, moves)

    bg, fg = chrome
    inputs = ["-loop", "1", "-framerate", str(FPS), "-i", bg]
    chains, labels = [], []
    keys = list(lay["panes"].keys())
    src_for = {}
    for k in keys:
        kind = lay["panes"][k]["kind"]
        src_for[k] = "op" if kind == "op" else shot.get("right", "dash") if k == "right" else k
    n = 1
    for k in keys:
        pn = lay["panes"][k]
        inputs += ["-ss", f"{a:.3f}", "-t", f"{src_len + 0.1:.3f}", "-i", sync[src_for[k]]]
        ptsx = f"(PTS-STARTPTS)/{speed}" if not shot.get("freeze") else "PTS-STARTPTS"
        frz = f",tpad=stop_mode=clone:stop_duration={out_dur:.2f}" if shot.get("freeze") else ""
        chains.append(f"[{n}:v]setpts={ptsx},fps={FPS}{frz},scale={int(pn['w'] * SS)}:{int(pn['h'] * SS)}:flags=bicubic[p{n}]")
        n += 1
    inputs += ["-loop", "1", "-framerate", str(FPS), "-i", fg]
    prev = "0:v"
    for i, k in enumerate(keys, start=1):
        pn = lay["panes"][k]
        chains.append(f"[{prev}][p{i}]overlay={int(pn['x'] * SS)}:{int(pn['y'] * SS)}:shortest=0[o{i}]")
        prev = f"o{i}"
    chains.append(f"[{prev}][{n}:v]overlay=0:0:shortest=0[sc]")
    chains.append(f"[sc]zoompan=z='{cam.expr(0)}':x='({cam.expr(1)})*{SS}-iw/zoom/2':y='({cam.expr(2)})*{SS}-ih/zoom/2':d=1:s={W}x{H}:fps={FPS},format=yuv420p[v]")
    script = work / f"shot{idx:02d}.txt"
    script.write_text(";\n".join(chains), encoding="utf-8")
    dst = work / f"shot{idx:02d}.mp4"
    sh([FFMPEG, "-y", *inputs, "-/filter_complex", script, "-map", "[v]", "-t", f"{out_dur:.3f}", "-r", FPS,
        "-c:v", "libx264", "-crf", "15", "-preset", "veryfast", "-pix_fmt", "yuv420p", dst])
    return dict(file=dst, dur=out_dur, a=a, speed=speed, cam=cam, lay=lay, shot=shot, right=shot.get("right", "dash"))


# ---------------------------------------------------------------- overlay items
def captions_box(lay, W, H):
    if H > W:
        return dict(x=50, w=W - 100, y=H - 420, fs=50)
    return dict(x=60, w=W - 120 - 40, y=H - 150, fs=34)


def build_items(rec, spec, shots, starts, total, with_captions=True):
    items = []
    for i, s in enumerate(shots):
        sp, lay, cam, shot = s["speed"], s["lay"], s["cam"], s["shot"]
        W, H = lay["W"], lay["H"]
        base = starts[i]

        def when(v):  # a number is seconds into the shot, a string is a recorded mark
            return (v if isinstance(v, (int, float)) else (rec.t(v) - s["a"]) / sp)

        for c in shot.get("captions", []) if with_captions else []:
            t0 = when(c["at"])
            t1 = t0 + c.get("dur", s["dur"] - t0 - 0.1)
            cb = captions_box(lay, W, H)
            items.append(dict(type="caption", t0=base + t0, t1=base + min(t1, s["dur"] + 0.3), x=cb["x"], y=cb["y"] if H > W else cb["y"], w=cb["w"], fs=cb["fs"],
                              en=c["en"], hi=c.get("hi", "")))
        for c in shot.get("callouts", []):
            t0 = when(c["at"])
            t1 = t0 + c.get("dur", 3.0)
            r = rec.rects[c["rect"]]
            pk = pane_key_for(lay, r["pane"], shot)
            x, y, w, h = to_scene(lay, pk, r)
            if c.get("shrink"):  # use a part of the element, e.g. only its left edge
                x, y, w, h = x + w * c["shrink"][0], y + h * c["shrink"][1], w * c["shrink"][2], h * c["shrink"][3]
            z, cx, cy = cam.at(min(t0 + 0.8, s["dur"]))
            ox, oy = (x - (cx - W / (2 * z))) * z, (y - (cy - H / (2 * z))) * z
            label = c.get("label", "")
            if c.get("text_from"):
                label = rec.texts.get(c["text_from"], label)
            items.append(dict(type=c.get("type", "callout"), kind=c.get("kind", "box"), t0=base + t0, t1=base + t1, x=ox, y=oy, w=w * z, h=h * z,
                              label=label, pad=c.get("pad", 10), fs=26 if W > H else 40))
        if shot["layout"] == "tri":
            act = auto_active(shot, lay, W, H)[0]
            for ai, a in enumerate(act):
                t0 = when(a["at"])
                t1 = when(act[ai + 1]["at"]) if ai + 1 < len(act) else s["dur"]
                z, cx, cy = cam.at(min(t0 + 0.8, s["dur"]))
                for key, p in lay["panes"].items():
                    ox, oy = (p["x"] - (cx - W / (2 * z))) * z, (p["y"] - (cy - H / (2 * z))) * z
                    if key == a["pane"]:
                        items.append(dict(type="frame", kind="box", t0=base + t0 + 0.2, t1=base + t1 + 0.1, x=ox, y=oy, w=p["w"] * z, h=p["h"] * z, label="", pad=10))
                    else:
                        items.append(dict(type="dim", alpha=0.32, t0=base + t0 + 0.1, t1=base + t1 + 0.1, x=ox, y=oy, w=p["w"] * z, h=p["h"] * z))
        for c in shot.get("trace", []):
            t0 = when(c["at"])
            ps = [lay["panes"][k] for k in c["path"]]
            pts = [[p["x"] + p["w"] * 0.5, p["y"] - 16] for p in ps]
            items.append(dict(type="trace", t0=base + t0, t1=base + t0 + c.get("dur", 3.0), pts=pts, arc=70, dur=c.get("draw", 1.6),
                              label=c.get("label", ""), lx=pts[-1][0] - 150, ly=pts[-1][1] - 70, fs=24))
        for c in shot.get("tags", []):
            t0 = when(c["at"])
            items.append(dict(type="tag", t0=base + t0, t1=base + t0 + c.get("dur", s["dur"] - t0), x=c["x"], y=c["y"], text=c["text"], fs=c.get("fs", 28 if W > H else 40)))
        for c in shot.get("extra", []):  # raw overlay items positioned in output pixels, times in shot seconds
            it = dict(c)
            it["t0"] = base + when(c["at"])
            it["t1"] = it["t0"] + c.get("dur", 3)
            items.append(it)
    return items


def add_cards(spec, items, total, W, H, stack):
    t = spec["title_card"]
    items.append(dict(type="card", kind="title", t0=0, t1=t["dur"], latin=spec["tagline"]["latin"], deva=spec["tagline"]["deva"], url=spec["url"],
                      sub=t.get("sub", ""), stack=stack, stag=t.get("stag", 0.5)))
    e = spec["end_card"]
    items.append(dict(type="card", kind="end", t0=total - e["dur"], t1=total, latin=spec["tagline"]["latin"], deva=spec["tagline"]["deva"], url=spec["url"],
                      sub=e.get("sub", ""), stack=stack, stag=e.get("stag", 0.5)))


def render_overlay(items, W, H, k, work, total):
    ov = work / "ov"
    if ov.exists():
        shutil.rmtree(ov)
    ov.mkdir()
    n = int(total * FPS) + 1
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport=dict(width=W, height=H))
        pg.goto((HERE / "overlay.html").as_uri())
        pg.evaluate("document.fonts.load('700 30px Mukta')")
        pg.wait_for_timeout(300)
        pg.evaluate("spec => setup(spec)", dict(W=W, H=H, k=k, items=items))
        pg.wait_for_timeout(300)
        pg.evaluate("window.draw(1e9)")
        blank = ov / "blank.png"
        pg.screenshot(path=str(blank), omit_background=True)
        spans = [(it["t0"] - 0.04, it["t1"] + 0.04) for it in items]
        for i in range(n):
            t = i / FPS
            dst = ov / f"{i:05d}.png"
            if any(a <= t <= c for a, c in spans):
                pg.evaluate("t => window.draw(t)", t)
                pg.screenshot(path=str(dst), omit_background=True)
            else:
                shutil.copyfile(blank, dst)
        b.close()
    return ov


def derive(spec_all, name):
    """A variant may be built from another one: same shots, other layout, a few shots dropped or retimed."""
    v = dict(spec_all["variants"][name])
    if "from" not in v:
        return v
    base = derive(spec_all, v["from"])
    out = {k: val for k, val in base.items() if k != "shots"}
    out.update({k: val for k, val in v.items() if k not in ("from", "layout_map", "override", "drop", "shots", "keep_camera")})
    shots = []
    for sh_ in base["shots"]:
        if sh_["id"] in v.get("drop", []):
            continue
        sh_ = {**sh_, **v.get("override", {}).get(sh_["id"], {})}
        lm = v.get("layout_map")
        if lm and "layout" not in v.get("override", {}).get(sh_["id"], {}):
            sh_["layout"] = lm.get(sh_.get("act", "op"), sh_["layout"])
        shots.append(sh_)
    return {**out, "shots": v.get("shots", shots)}


def auto_active(shot, lay, W, H, rel=lambda v: v):
    """Triptych: moves the camera slightly onto the active pane (a list of {at, pane})."""
    act = shot.get("active") or [{"at": 0, "pane": shot.get("act", "op")}]
    cams = []
    for a in act:
        p = lay["panes"][a["pane"]]
        cams.append(dict(at=rel(a["at"]), dur=0.8, to=dict(focus=a["pane"], maxz=1.28, pad=1.0)))
    return act, cams


# ---------------------------------------------------------------- main assembly
def compose(run, variant, out, beats_path, keep=False, only=None):
    spec_all = json.loads(Path(beats_path).read_text(encoding="utf-8"))
    vname = variant
    nocap = variant.endswith("_nocap")
    if nocap:
        variant = variant[: -len("_nocap")]
    spec = {**{k: v for k, v in spec_all.items() if k != "variants"}, **derive(spec_all, variant)}
    rec = Rec(run)
    work = rec.dir / "work"
    work.mkdir(exist_ok=True)
    total_src = rec.marks["end"] + 3
    sync = sync_panes(rec, work, total_src)
    shots, chromes = [], {}
    wdir = work / vname
    wdir.mkdir(exist_ok=True)
    if only:
        spec["shots"] = [s_ for s_ in spec["shots"] if s_["id"] in only]
    for i, shot in enumerate(spec["shots"]):
        ln = shot["layout"]
        if ln not in chromes:
            chromes[ln] = render_chrome(ln, work)
        print(f"  shot {i + 1}/{len(spec['shots'])}: {shot.get('id', '')}", flush=True)
        shots.append(build_shot(rec, spec, shot, i, sync, chromes[ln], wdir))
    # join with short fades; a hard cut is a 1-frame fade
    starts, cum = [0.0], shots[0]["dur"]
    chain, last = [], "0:v"
    inputs = ["-i", shots[0]["file"]]
    for i in range(1, len(shots)):
        d = max(0.04, min(0.15, shots[i]["shot"].get("trans", 0.4)))  # hard-ish cuts: no two layouts overlapping
        off = cum - d
        starts.append(off)
        inputs += ["-i", shots[i]["file"]]
        kind = shots[i]["shot"].get("transition", "fade")
        chain.append(f"[{last}][{i}:v]xfade=transition={kind}:duration={d:.3f}:offset={off:.3f}[x{i}]")
        last = f"x{i}"
        cum = off + shots[i]["dur"]
    total = cum
    W, H = shots[0]["lay"]["W"], shots[0]["lay"]["H"]
    items = build_items(rec, spec, shots, starts, total, with_captions=not nocap)
    # pane-swap covers sit on shot boundaries: slide in, hold across the cut, slide out
    for i, s in enumerate(shots):
        cv = s["shot"].get("cover")
        if cv and not s["lay"]["panes"].get("right") is None:
            lay = s["lay"]
            p = lay["panes"][cv.get("pane", "right")]
            items.append(dict(type="cover", t0=starts[i] - 0.45, t1=starts[i] + 0.7, x=p["x"], y=p["y"], w=p["w"], h=p["h"], label=cv["label"], sub=cv.get("sub", ""), tin=0.4, tout=0.5))
    add_cards(spec, items, total, W, H, stack=H > W)
    k = 1.0 if H < W else 1.0
    ov = render_overlay(items, W, H, k, wdir, total)
    # Two steps (joining and overlaying in one graph mixed up the shots): join the shots, then lay the graphics on.
    graph = ";".join(chain) + f";[{last}]null[v]" if chain else "[0:v]null[v]"
    (wdir / "join.txt").write_text(graph, encoding="utf-8")
    joined = wdir / "joined.mp4"
    sh([FFMPEG, "-y", *inputs, "-/filter_complex", wdir / "join.txt", "-map", "[v]", "-r", FPS,
        "-c:v", "libx264", "-crf", "14", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-t", f"{total:.2f}", joined])
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sh([FFMPEG, "-y", "-i", joined, "-framerate", FPS, "-i", ov / "%05d.png", "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[v]", "-map", "[v]",
        "-r", FPS, "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-t", f"{total:.2f}", out])
    if not keep:
        shutil.rmtree(ov, ignore_errors=True)
        for s in shots:
            s["file"].unlink(missing_ok=True)
    print(f"wrote {out} ({total:.1f} s)")
    return total


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run", help="folder written by record.py")
    ap.add_argument("--variant", default="classic")
    ap.add_argument("--out")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--outdir")
    ap.add_argument("--beats", default=str(HERE / "beats.json"))
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--only", help="comma-separated shot ids, for quick checks of a few shots")
    a = ap.parse_args()
    only = set(a.only.split(",")) if a.only else None
    names = json.loads(Path(a.beats).read_text(encoding="utf-8"))["outputs"]
    if a.all:
        for variant, fname in names.items():
            compose(a.run, variant, Path(a.outdir) / fname, a.beats, a.keep, only)
    else:
        compose(a.run, a.variant, a.out or str(Path(a.outdir or ".") / names[a.variant]), a.beats, a.keep, only)


if __name__ == "__main__":
    main()
