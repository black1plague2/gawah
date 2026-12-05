"""Four motion grammars and a shared, source-faithful narrated edit.

The public interfaces are edit_plan(cut), preset(name), and frame(...).
All timings are edit seconds. Source marks are resolved by narrated.py.
"""
from dataclasses import dataclass
from functools import lru_cache
from math import sin, pi
from pathlib import Path
import textwrap

from PIL import Image, ImageDraw, ImageFont


FPS = 25
MAIN = [
    ("intro", 0, 8, "A number on paper.\nWho can check it?", "A Hindi voice logbook for the factory floor"),
    ("live_intro", 8, 12, "Speak in Hindi.", "Gemini Live · real worker audio"),
    ("live", 12, 25, "Listen. Check.", "Hindi worker + Hindi read-back"),
    ("confirm", 25, 34, "Haan saves.", "A tap or a plain yes/no · silence never confirms"),
    ("witness", 34, 47, "Voice ≠ dial.", "Independent photo check · Needs review"),
    ("review", 47, 59, "A person decides.", "The review is sealed · the original stays intact"),
    ("ask", 59, 73, "Ask the records.", "Ask Gawah · read-only answers with figures"),
    ("tamper", 73, 84, "Change a number.\nBreak the seal.", "Local tamper demonstration · same release"),
    ("noise", 84, 93, "Real noise.\nA small test.", "11 of 12 real mixer clips · not a universal accuracy claim"),
    ("architecture", 93, 105, "One witnessed path.", "Google Cloud · Vertex AI · Application Default Credentials"),
    ("tagline", 105, 112, "Bolo. Dikhao.\nGawah hai.", "Speak it. Show it. Gawah is the witness."),
]
SHORT = [
    ("intro", 0, 7, "Speak. Check. Seal.", "Gawah · a Hindi production logbook"),
    ("live", 7, 18, "Listen. Check.", "Real Hindi worker + read-back"),
    ("confirm", 18, 25, "Haan saves.", "A tap or a plain yes/no"),
    ("witness", 25, 34, "Voice ≠ dial.", "Independent photo check · Needs review"),
    ("review", 34, 42, "A person decides.", "A sealed supervisor review"),
    ("ask", 42, 46, "Ask the records.", "Read-only answers from saved records"),
    ("tamper", 46, 49, "The seal breaks.", "Local tamper demonstration"),
    ("architecture", 49, 55, "One witnessed path.", "Gemini Live + ADK + vision · Vertex AI"),
    ("tagline", 55, 60, "Bolo. Dikhao.\nGawah hai.", "Gemini Live + ADK + vision · Vertex AI"),
]
TEASER = [
    ("intro", 0, 5, "Say it.\nWitness it.", "Gawah"),
    ("live", 5, 13, "Hindi in.\nRead-back out.", "Listen before you confirm"),
    ("witness", 13, 20, "Voice ≠ dial.", "Flagged for a person"),
    ("tagline", 20, 25, "Bolo.\nDikhao.\nGawah hai.", "A witnessed production logbook"),
]


def edit_plan(cut="main"):
    """Return contiguous beat slots, never speeding narration to meet a runtime."""
    rows = {"main": MAIN, "backup": MAIN, "short": SHORT, "teaser": TEASER}
    if cut not in rows:
        raise ValueError(f"Unknown cut: {cut}")
    return [dict(id=i, start=a, end=b, headline=h, sub=s) for i, a, b, h, s in rows[cut]]


@dataclass(frozen=True)
class Preset:
    name: str
    paper: str
    ink: str
    accent: str
    muted: str
    font: str
    bold: str
    transition: str


PRESETS = {
    "A-paper": Preset("A-paper", "#f4f0e4", "#172024", "#294f92", "#64706f", "georgia.ttf", "georgiab.ttf", "ink-wipe"),
    "B-kinetic": Preset("B-kinetic", "#f8f53d", "#121313", "#d13821", "#4c4b37", "arial.ttf", "arialbd.ttf", "whip"),
    "C-cinematic": Preset("C-cinematic", "#09131f", "#f5f6f7", "#70cfdf", "#a2b1bf", "segoeuil.ttf", "segoeuisb.ttf", "iris"),
    "D-grid": Preset("D-grid", "#e9f0f3", "#142f3a", "#126e75", "#5d7881", "consola.ttf", "consolab.ttf", "grid-snap"),
}


def preset(name):
    try:
        return PRESETS[name]
    except KeyError:
        raise ValueError(f"Unknown style {name}; choose {', '.join(PRESETS)}") from None


def ease(p):
    p = max(0, min(1, p))
    return 1 - (1 - p) ** 3


@lru_cache(maxsize=256)
def font(name, size):
    path = Path("C:/Windows/Fonts") / name
    if not path.exists():
        path = Path("C:/Windows/Fonts/arial.ttf")
    return ImageFont.truetype(str(path), int(size))


def safe_regions(width, height):
    """Caption and evidence regions are disjoint in both output orientations."""
    if height > width:
        return {"evidence": (54, 480, width - 54, 1430), "captions": (54, 1510, width - 54, height - 110)}
    return {"evidence": (620, 200, width - 60, 880), "captions": (70, 940, width - 70, height - 28)}


def _wrap(draw, text, face, max_width):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if line and draw.textlength(trial, font=face) > max_width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
    return lines


def _text(draw, xy, text, face, fill, width, spacing=12, limit=None):
    y = xy[1]
    for line in _wrap(draw, text, face, width)[:limit]:
        draw.text((xy[0], y), line, font=face, fill=fill, stroke_width=0)
        y += face.size + spacing
    return y


def caption_chunks(text, start, end, max_chars=78):
    """Caption lines get at least two seconds; lines follow measured speech slots."""
    if not text.strip() or end <= start:
        return []
    words = text.split()
    chunks, cur = [], []
    for word in words:
        if cur and len(" ".join(cur + [word])) > max_chars:
            chunks.append(" ".join(cur)); cur = []
        cur.append(word)
    if cur:
        chunks.append(" ".join(cur))
    max_count = max(1, int((end - start) / 2))
    while len(chunks) > max_count:
        chunks[-2:] = [chunks[-2] + " " + chunks[-1]]
    step = (end - start) / len(chunks)
    return [dict(start=start + i * step, end=start + (i + 1) * step, text=t) for i, t in enumerate(chunks)]


def _fit(source, size, box=None):
    if box:
        source = source.crop(tuple(map(int, box)))
    source = source.copy()
    source.thumbnail(tuple(map(int, size)), Image.Resampling.LANCZOS)
    return source


def _pane(image, source, box, p, rel, *, crop=None, focus=None, label="", zoom=0.025):
    """A camera move inside a fixed evidence window; it never moves under captions."""
    draw = ImageDraw.Draw(image)
    x0, y0, x1, y1 = map(int, box)
    w, h = x1 - x0, y1 - y0
    draw.rounded_rectangle((x0 - 5, y0 - 5, x1 + 5, y1 + 5), radius=18, fill=p.ink)
    # Camera settles before a highlight. Use a small push instead of a distracting oscillation.
    if focus:
        crop = focus
    src = source.crop(tuple(map(int, crop))) if crop else source
    scale = min(w / src.width, h / src.height)
    sw, sh = int(src.width * scale), int(src.height * scale)
    pane = Image.new("RGB", (w, h), "#f7f6ef")
    src = src.resize((sw, sh), Image.Resampling.BICUBIC)
    pane.paste(src, ((w-sw)//2, (h-sh)//2))
    push = 1 + zoom * ease(rel / 5)
    pw, ph = int(w * push), int(h * push)
    pane = pane.resize((pw, ph), Image.Resampling.BICUBIC)
    px = max(0, min(pw-w, int((pw-w) * (0.4 + 0.2 * ease(rel/6)))))
    pane = pane.crop((px, (ph-h)//2, px+w, (ph-h)//2+h))
    image.paste(pane, (x0, y0))
    if label:
        draw = ImageDraw.Draw(image)
        draw.text((x0+12, y0-39), label, font=font(p.bold, 22), fill=p.muted)


def _stamp(draw, centre, radius, p, rel, broken=False):
    q = ease(rel / 0.55)
    if q <= 0:
        return
    cx, cy = centre
    r = radius * (1.4 - 0.4 * q)
    color = "#ca4038" if broken else p.accent
    draw.ellipse((cx-r,cy-r,cx+r,cy+r), outline=color, width=5)
    draw.ellipse((cx-r+9,cy-r+9,cx+r-9,cy+r-9), outline=color, width=2)
    face = font(p.bold, 24)
    txt = "BROKEN" if broken else "SEALED"
    draw.text((cx-draw.textlength(txt,font=face)/2,cy+8),txt,font=face,fill=color)
    if broken:
        draw.line((cx-20,cy-25,cx-2,cy-5,cx+7,cy-20,cx+26,cy-2),fill=color,width=6)
    else:
        draw.line((cx-24,cy-21,cx-6,cy-5,cx+28,cy-38),fill=color,width=6)


def _highlight(draw, box, p, rel, broken=False):
    x0,y0,x1,y1=box
    color = "#ce473c" if broken else p.accent
    q=ease(rel/.65)
    segments=[(x0,y0,x1,y0),(x1,y0,x1,y1),(x1,y1,x0,y1),(x0,y1,x0,y0)]
    for i, (a,b,c,d) in enumerate(segments):
        z=max(0,min(1,q*4-i))
        if z:
            draw.line((a,b,a+(c-a)*z,b+(d-b)*z),fill=color,width=5)


def _architecture(image, p, rel, W, H):
    draw=ImageDraw.Draw(image)
    vertical=H>W
    nodes=[("Hindi audio","Gemini Live + ADK"),("Dial photo","Gemini vision"),("Haan + rules","Save tools"),("Saved records","SHA-256 seal"),("Owner question","ADK analyst")]
    x0=110 if vertical else 100
    y0=450 if vertical else 300
    gap=190 if vertical else 315
    for i,(label,sub) in enumerate(nodes):
        delay=i*.8
        q=ease((rel-delay)/.7)
        if q<=0:continue
        x=x0 if vertical else x0+i*gap
        y=y0+i*190 if vertical else y0+(i%2)*160
        w=850 if vertical else 290; h=145
        y+=int((1-q)*35)
        draw.rounded_rectangle((x,y,x+w,y+h),radius=16,fill=p.ink,outline=p.accent,width=3)
        face=font(p.bold,34 if vertical else 28)
        draw.text((x+22,y+23),label,font=face,fill=p.paper)
        draw.text((x+22,y+79),sub,font=font(p.font,28 if vertical else 24),fill=p.paper)
        if i and not vertical:
            px=x0+(i-1)*gap+290; py=y0+((i-1)%2)*160+72
            draw.line((px,py,x-9,y+72),fill=p.accent,width=4)
            draw.polygon([(x-9,y+72),(x-23,y+62),(x-23,y+82)],fill=p.accent)
        if i and vertical:
            draw.line((x+425,y-43,x+425,y-9),fill=p.accent,width=4)
    draw.text((x0, y0+480 if not vertical else 1470),"All model calls: Vertex AI + ADC",font=font(p.bold,34),fill=p.accent)


def frame(style, beat, t, sources, *, width=1920, height=1080, caption="", focuses=None, phase="", secondary=None, total_duration=None):
    """Render one evaluated frame from real page images and the shared beat plan."""
    p=preset(style); W,H=width,height; vertical=H>W
    image=Image.new("RGB",(W,H),p.paper)
    draw=ImageDraw.Draw(image)
    rel=t-beat["start"]; dur=beat["end"]-beat["start"]; ident=beat["id"]
    total_duration=total_duration or (25 if vertical else 112)
    focuses=focuses or {}
    dark=style=="C-cinematic"
    if style=="A-paper":
        for y in range(166,H-170,46):draw.line((0,y,W,y),fill="#e0ddcf",width=1)
        draw.line((48,0,48,H),fill="#d7c5b5",width=2)
    elif style=="B-kinetic":
        # Editorial pace comes from scene masks, type and a moving baseline.
        draw.rectangle((W-32,0,W,H),fill=p.ink)
        draw.rectangle((0,H-7,int(W*(t/112)),H),fill=p.accent)
    elif style=="C-cinematic":
        # Layered elliptical light pools establish depth without obscuring evidence.
        draw.ellipse((W*.28,-H*.5,W*1.08,H*.9),fill="#10283a")
        draw.ellipse((W*.52,H*.25,W*1.2,H*1.08),fill="#0c2030")
    else:
        for x in range(0,W,80):draw.line((x,0,x,H),fill="#d9e4e9",width=1)
        for y in range(0,H,80):draw.line((0,y,W,y),fill="#d9e4e9",width=1)
    margin=70 if not vertical else 60
    brand="GAWAH / witnessed production" if style=="D-grid" else "Gawah  /  Bolo. Dikhao. Gawah hai."
    draw.text((margin,42 if not vertical else 70),brand,font=font(p.bold,25 if not vertical else 34),fill=p.accent)
    draw.text((W-(190 if not vertical else 220),45 if not vertical else 78),f"{int(t):02d} / {total_duration}",font=font("consola.ttf",22 if not vertical else 28),fill=p.muted)
    special=ident in ("intro","tagline","noise","architecture")
    if special:
        if ident=="architecture":
            _text(draw,(margin,130 if not vertical else 190),beat["headline"],font(p.bold,64 if not vertical else 76),p.ink,W-margin*2)
            _architecture(image,p,rel,W,H)
            draw=ImageDraw.Draw(image)
        elif ident=="noise":
            _text(draw,(margin,160 if not vertical else 220),beat["headline"],font(p.bold,68 if not vertical else 85),p.ink,750 if not vertical else W-120)
            # A count-up is explicitly the score from the small real-mixer set.
            n=min(11,int(11*ease(rel/1.7)))
            draw.text((900 if not vertical else 100,230 if not vertical else 600),f"{n} / 12",font=font(p.bold,190 if not vertical else 200),fill=p.accent)
            for i in range(12):
                x=(900 if not vertical else 100)+(i%6)*95
                y=(540 if not vertical else 1000)+(i//6)*65
                draw.rounded_rectangle((x,y,x+74,y+40),radius=6,fill=p.accent if i<n else ("#8a4b3f" if i==11 else p.muted))
            _text(draw,(margin,670 if not vertical else 1250),"11 of 12 real mixer clips parsed correctly.\nSynthetic 0 dB noise remains a hard limit.",font(p.font,34 if not vertical else 45),p.ink,1500 if not vertical else W-120)
        else:
            h=beat["headline"]
            if ident=="intro":
                if style=="B-kinetic":h="Speak.\nCheck.\nSeal."
                elif style=="C-cinematic":h="Every number.\nA witness."
                elif style=="D-grid":h="01 / Speak\n02 / Check\n03 / Seal"
            fs=(96 if style=="A-paper" else 120 if style=="B-kinetic" else 104 if dark else 87) if not vertical else 110
            ox=int((1-ease(rel/.65))*(100 if style=="B-kinetic" else 25))
            y=230 if not vertical else 330
            if ident=="tagline":y=220 if not vertical else 350
            _text(draw,(margin+ox,y),h,font(p.bold,fs),p.ink,W-440 if not vertical else W-120,spacing=17)
            _text(draw,(margin,710 if not vertical else 1200),beat["sub"],font(p.font,33 if not vertical else 44),p.muted,W-370 if not vertical else W-120)
            if not vertical:
                _stamp(draw,(W-230,350),100,p,rel-1.4)
            if ident=="tagline":
                draw.text((margin,820 if not vertical else 1380),"gawah-508139759160.asia-south1.run.app/demo",font=font("consola.ttf",26 if not vertical else 25),fill=p.accent)
    else:
        # Headers never sit over product evidence, and captions have their own lower region.
        if vertical:
            _text(draw,(margin,180),beat["headline"],font(p.bold,76),p.ink,W-120,spacing=14)
            _text(draw,(margin,390),beat["sub"],font(p.font,30),p.muted,W-120)
        elif dark:
            # Cinematic staging uses a floating headline over a centred device;
            # paper/kinetic/grid retain the editorial left-column composition.
            _text(draw,(105,190),beat["headline"].replace("\n"," "),font(p.bold,58),p.ink,W-210,spacing=10)
            _text(draw,(105,895),beat["sub"],font(p.font,25),p.muted,W-210,spacing=7)
        else:
            fs=69 if style=="A-paper" else 78 if style=="B-kinetic" else 66 if dark else 61
            off=int((1-ease(rel/.5))*(140 if style=="B-kinetic" else 22))
            _text(draw,(margin-off,240),beat["headline"],font(p.bold,fs),p.ink,500,spacing=13)
            _text(draw,(margin,530),beat["sub"],font(p.font,29),p.muted,460,spacing=11)
        active="op" if ident in ("live_intro","live","witness") or phase=="phone" else "reg" if phase=="register" else "dash"
        if active not in sources:active=next(iter(sources),None)
        if active:
            if vertical:
                box=(100,520,W-100,1420)
            elif style=="A-paper":box=(640,210,W-75,880)
            elif style=="B-kinetic":box=(650,235,W-80,875)
            elif style=="C-cinematic":
                dx=int(8*sin(rel/3))
                box=(760+dx,300,1160+dx,870) if active=="op" else (125+dx,295,W-125+dx,865)
                draw.rounded_rectangle((box[0]-20,box[1]-20,box[2]+20,box[3]+20),radius=30,outline="#26556b",width=12)
            else:box=(650,205,W-65,875)
            crop=focuses.get(active)
            if active=="op" and not crop:crop=(0,140,390,1050)
            _pane(image,sources[active],box,p,rel,crop=crop,label={"op":"OPERATOR / real Live session","dash":"OWNER / saved records","reg":"REGISTER / sealed review"}[active],zoom=.035 if style=="C-cinematic" else .015)
            draw=ImageDraw.Draw(image)
            if rel>1.2:
                _highlight(draw,(box[0]+8,box[1]+8,box[2]-8,box[3]-8),p,rel-1.2,ident=="tamper")
            if ((ident=="confirm" and phase=="dashboard") or (ident=="review" and phase=="register")) and rel>1.5:
                stamp_at=(W-150,205) if dark and not vertical else (490,630) if style=="D-grid" and not vertical else (490 if not vertical else W-150,740 if not vertical else 1300)
                _stamp(draw,stamp_at,60 if dark else 68,p,rel-1.5)
            if ident=="tamper" and rel>2.3:
                stamp_at=(W-150,205) if dark and not vertical else (490,630) if style=="D-grid" and not vertical else (490 if not vertical else W-150,740 if not vertical else 1300)
                _stamp(draw,stamp_at,60 if dark else 68,p,rel-2.3,True)
            if phase=="wait":
                label="WAIT EDITED / photo check"
                draw.rounded_rectangle((box[0]+16,box[1]+18,box[0]+440,box[1]+61),radius=5,fill=p.ink)
                draw.text((box[0]+28,box[1]+24),label,font=font(p.bold,25),fill=p.paper)
            if style=="D-grid" and not vertical:
                # Secondary panes retain the same source clock and grid snaps.
                for i,k in enumerate(k for k in ("op","dash","reg") if k!=active and k in sources):
                    bx=74+i*238; by=700
                    _pane(image,sources[k],(bx,by,bx+215,by+135),p,rel,label=k.upper(),zoom=0)
                draw=ImageDraw.Draw(image)
                # Animated route tells the eye how a confirmed record reaches the owner.
                q=ease((rel-1)/1.3)
                if q>0:draw.line((90,870,90+int(400*q),870),fill=p.accent,width=4)
    draw=ImageDraw.Draw(image)
    # Rhythm in the transitions: a short style-specific mask withdraws, never over a reading interval.
    q=1-ease(rel/.35)
    if q>0 and ident!="intro":
        if style=="A-paper":draw.rectangle((W*(1-q),110,W,H-180),fill=p.accent)
        elif style=="B-kinetic":draw.polygon([(W*(1-q),110),(W,110),(W,H-180),(W*(1-q)-130,H-180)],fill=p.ink)
        elif style=="D-grid":
            for i in range(7):
                if q>i/8:draw.rectangle((i*W/7,110,(i+1)*W/7,110+(H-290)*q),fill=p.accent)
        elif style=="C-cinematic":
            # Iris reveal belongs to the dark product stage and lasts only .35s.
            cover=Image.new("RGB",(W,H),p.paper)
            mask=Image.new("L",(W,H),0)
            radius=int((1-q)*max(W,H)*1.2)
            ImageDraw.Draw(mask).ellipse((W//2-radius,H//2-radius,W//2+radius,H//2+radius),fill=255)
            image=Image.composite(image,cover,mask)
            draw=ImageDraw.Draw(image)
    if caption:
        cb=safe_regions(W,H)["captions"]; x0,y0,x1,y1=cb
        draw.rounded_rectangle(cb,radius=10,fill=p.ink)
        face=font("arialbd.ttf",39 if not vertical else 48)
        lines=_wrap(draw,caption,face,x1-x0-42)
        while len(lines)>2 and face.size>25:
            face=font("arialbd.ttf",face.size-2)
            lines=_wrap(draw,caption,face,x1-x0-42)
        if len(lines)>2:
            raise ValueError(f"Caption exceeds the safe region: {caption!r}")
        ty=y0+(y1-y0-len(lines)*(face.size+5))/2
        for line in lines:
            tw=draw.textlength(line,font=face)
            draw.text(((W-tw)/2,ty),line,font=face,fill=p.paper)
            ty+=face.size+5
    if secondary:
        # Narration and a translated Hindi line may overlap audibly. They get
        # separate safe bands, leaving the product evidence unobscured.
        x0,y0,x1,y1=(60,1450,W-60,1510) if vertical else (70,102,W-70,169)
        draw.rounded_rectangle((x0,y0,x1,y1),radius=8,fill=p.accent)
        face=font("arialbd.ttf",32 if not vertical else 29)
        lines=_wrap(draw,secondary,face,x1-x0-34)
        while len(lines)>2 and face.size>24:
            face=font("arialbd.ttf",face.size-2);lines=_wrap(draw,secondary,face,x1-x0-34)
        if len(lines)>2:raise ValueError(f"Narration caption exceeds safe region: {secondary!r}")
        ty=y0+(y1-y0-len(lines)*(face.size+2))/2-1
        for line in lines:
            tw=draw.textlength(line,font=face)
            draw.text(((W-tw)/2,ty),line,font=face,fill=p.paper)
            ty+=face.size+2
    # Thin progress line is a navigation cue, not an invented product metric.
    full=total_duration
    draw.rectangle((0,H-5,int(W*min(1,t/full)),H),fill=p.accent)
    return image
