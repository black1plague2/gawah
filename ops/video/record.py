"""Scripted, repeatable recorder for the Gawah demo video.

    python ops/video/record.py http://127.0.0.1:8799 --out ops/video/out/run1 \
        --clip1 <r01.wav> --clip2 <r14.wav> --dial <d10.jpg> [--tamper --data-dir <DATA_DIR>]

Three browser contexts are recorded at the same time: the operator phone (/operator),
the dashboard (/dashboard) and the register (/audit). Nobody speaks: the voice clips are
fed through the operator page's normal hold-to-speak path by replacing getUserMedia in
the page with a stream that plays the WAV (no real microphone, no change to the app).
The dial photo goes in through the normal "Dial photo" file chooser.

While it runs, it logs named marks (seconds on a shared clock) and the on-screen
rectangles of the elements worth pointing at. compose.py turns that into the edit.
Nothing here is committed: voice, photos and video stay under ops/video/out/.
"""
import argparse
import json
import sqlite3
import time
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright
from audio import write_live_audio

PHONE = dict(w=390, h=1200, scale=1)
DESK = dict(w=1280, h=800, scale=1)

CURSOR_JS = """
(() => {
  const dot = document.createElement('div');
  dot.style.cssText = 'position:fixed;z-index:2147483647;width:18px;height:18px;margin:-9px 0 0 -9px;border-radius:50%;border:2px solid #14171A;background:rgba(245,243,236,.85);pointer-events:none;left:-50px;top:-50px;transition:transform .12s ease-out';
  const add = () => document.documentElement.appendChild(dot);
  document.documentElement ? add() : addEventListener('DOMContentLoaded', add);
  addEventListener('mousemove', e => { dot.style.left = e.clientX + 'px'; dot.style.top = e.clientY + 'px'; }, true);
  addEventListener('mousedown', () => { dot.style.transform = 'scale(.7)'; }, true);
  addEventListener('mouseup', () => { dot.style.transform = 'scale(1)'; }, true);
})();
"""

MIC_JS = """
(() => {
  const orig = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  window.__clipEnded = false;
  navigator.mediaDevices.getUserMedia = async (c) => {
    if (!c || !c.audio || !window.__clip) return orig(c);
    const ctx = new AudioContext(); await ctx.resume();
    const buf = await ctx.decodeAudioData(await (await fetch('/__clip/' + window.__clip)).arrayBuffer());
    const src = ctx.createBufferSource(); src.buffer = buf;
    const dest = ctx.createMediaStreamDestination(); src.connect(dest);
    src.onended = () => { window.__clipEnded = true; };
    window.__clipEnded = false;
    window.__clipStartWall = Date.now() / 1000 + 0.6;
    src.start(ctx.currentTime + 0.6); // the page's worklet needs a moment to start listening
    return dest.stream;
  };
})();
"""


def wav_seconds(path):
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


class Run:
    def __init__(self, args):
        self.a = args
        self.marks, self.rects, self.created, self.texts = {}, {}, {}, {}
        self.t0 = time.monotonic()
        self.t0_wall = time.time()
        self.packets, self.speech = [], []
        self.recording = False

    def socket_frame(self, payload):
        if not self.recording:
            return
        if isinstance(payload, bytes):
            self.packets.append((self.T(), payload))
        else:
            try:
                msg = json.loads(payload)
            except (ValueError, TypeError):
                return
            if msg.get("type") in ("transcript_in", "transcript_out", "draft", "saved"):
                self.speech.append({"at": self.T(), "message": msg})

    def T(self):
        return round(time.monotonic() - self.t0, 3)

    def mark(self, name):
        self.marks[name] = self.T()
        print(f"[{self.marks[name]:7.2f}] {name}", flush=True)

    def rect(self, name, pane, page, selector, nth=0):
        box = page.locator(selector).nth(nth).bounding_box()
        if box:
            self.rects[name] = dict(pane=pane, x=box["x"], y=box["y"], w=box["width"], h=box["height"])
        else:
            print(f"  (no box for {name}: {selector})")

    def wait(self, seconds):
        time.sleep(seconds)


def glide(page, x, y, steps=24):
    page.mouse.move(x, y, steps=steps)


def centre(page, selector):
    b = page.locator(selector).first.bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def settle_scroll(page, still=4, limit=6.0):
    """Wait until a smooth scroll has really stopped (recording makes it slower than it looks)."""
    last, n, t0 = None, 0, time.monotonic()
    while n < still and time.monotonic() - t0 < limit:
        y = page.evaluate("window.scrollY")
        n = n + 1 if y == last else 0
        last = y
        time.sleep(0.12)


def ensure_visible(page, selector):
    """A phone page is longer than its screen: scroll the target into view the way a thumb would."""
    b = page.locator(selector).first.bounding_box()
    vh = page.viewport_size["height"]
    if b["y"] < 8 or b["y"] + b["height"] > vh - 8:
        page.evaluate("s => document.querySelector(s).scrollIntoView({behavior: 'smooth', block: 'center'})", selector)
        time.sleep(0.3)
        settle_scroll(page)


def click(page, selector, pause=0.35):
    ensure_visible(page, selector)
    x, y = centre(page, selector)
    glide(page, x, y)
    time.sleep(pause)
    page.mouse.click(x, y)


def hold_clip(run, op, clip_name, seconds):
    """Hold the mic button while the clip plays, as an operator would."""
    op.evaluate("n => { window.__clip = n; window.__clipEnded = false; }", clip_name)
    if op.evaluate("window.scrollY") > 4:
        op.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
        time.sleep(0.3)
        settle_scroll(op)
    x, y = centre(op, "#mic")
    glide(op, x, y)
    time.sleep(0.3)
    op.mouse.down()
    deadline = time.monotonic() + seconds + 12
    time.sleep(1.0)
    while time.monotonic() < deadline and not op.evaluate("window.__clipEnded"):
        time.sleep(0.1)
    time.sleep(0.35)
    op.mouse.up()
    run.marks[f"{clip_name}_audio_start"] = round(op.evaluate("window.__clipStartWall") - run.t0_wall, 3)


def speak_until_readback(run, op, clip_name, seconds, tag, out, tries=2):
    """Hold the mic with the clip until the read-back shows; one reload and retry if Live stays silent."""
    for attempt in range(tries):
        run.mark(f"{tag}_start")
        hold_clip(run, op, clip_name, seconds)
        run.mark(f"{tag}_released")
        try:
            op.wait_for_selector("#yesno:not([hidden])", timeout=35000)
            return
        except Exception:
            print("  no read-back; page says:", op.evaluate("document.body.innerText")[:300].replace(chr(10), " | "))
            op.screenshot(path=str(out / f"debug_{tag}_{attempt}.png"))
            if attempt + 1 == tries:
                raise
            op.reload()
            op.wait_for_selector("#mic:not([disabled])", timeout=30000)
            time.sleep(2.0)


def scroll_to(page, selector, block="start"):
    page.evaluate("([s, b]) => document.querySelector(s).scrollIntoView({behavior: 'smooth', block: b})", [selector, block])
    time.sleep(0.3)
    settle_scroll(page)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("base", help="server base URL, e.g. http://127.0.0.1:8799 (use a local server)")
    ap.add_argument("--out", default="ops/video/out/run1")
    ap.add_argument("--clip1", required=True, help="WAV for beat 2, e.g. voice/wav/quiet/r01.wav")
    ap.add_argument("--clip2", required=True, help="WAV for beat 3, e.g. voice/wav/quiet/r14.wav")
    ap.add_argument("--dial", required=True, help="dial photo for beat 3, e.g. voice/dials/d10.jpg")
    ap.add_argument("--question", default="Why were rejects higher today?")
    ap.add_argument("--reviewer", default="Ramesh")
    ap.add_argument("--tamper", action="store_true", help="edit one row in the local database at the end (needs --data-dir)")
    ap.add_argument("--data-dir", help="DATA_DIR of the LOCAL server, only used by --tamper")
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    if a.tamper and (not a.data_dir or not a.base.startswith(("http://127.0.0.1:", "http://localhost:"))):
        ap.error("--tamper requires a local server and an explicit scratch --data-dir")
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    clips = {"c1": Path(a.clip1), "c2": Path(a.clip2)}
    run = Run(a)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not a.headed, args=[
            "--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream"])

        def make(name, size, init=()):
            ctx = browser.new_context(
                viewport=dict(width=size["w"], height=size["h"]), device_scale_factor=size["scale"],
                record_video_dir=str(out / "raw" / name), record_video_size=dict(width=int(size["w"] * size["scale"]), height=int(size["h"] * size["scale"])),
                locale="en-IN", permissions=["microphone"])
            for js in init:
                ctx.add_init_script(js)
            ctx.route("**/__clip/*", lambda route: route.fulfill(
                body=clips[route.request.url.rsplit("/", 1)[1]].read_bytes(), content_type="audio/wav"))
            run.created[name] = time.monotonic()
            return ctx, ctx.new_page()

        octx, op = make("op", PHONE, [MIC_JS])
        op.on("websocket", lambda ws: ws.on("framereceived", run.socket_frame))
        dctx, dash = make("dash", DESK)
        rctx, reg = make("reg", DESK)
        op.goto(a.base + "/operator")
        dash.goto(a.base + "/dashboard")
        reg.goto(a.base + "/audit")
        op.wait_for_selector("#mic:not([disabled])", timeout=30000)
        op.wait_for_function("document.querySelector('#engine-select')?.value === 'live'", timeout=10000)
        dash.wait_for_function("document.querySelector('#count-all').textContent.trim() !== '—'", timeout=20000)
        reg.wait_for_selector("#stamp:not([hidden])", timeout=20000)
        time.sleep(1.5)
        run.t0 = time.monotonic()
        run.t0_wall = time.time()
        run.recording = True
        for name in run.created:  # how far into each video the shared clock starts
            run.created[name] = run.t0 - run.created[name]
        run.mark("start")
        run.rect("op_mic", "op", op, "#mic")
        run.rect("dash_seal_chip", "dash", dash, "#seal-chip")
        run.rect("dash_count_all", "dash", dash, "#count-all")
        run.rect("reg_stamp", "reg", reg, "#stamp")
        time.sleep(2.0)

        # ---- beat 2: one spoken batch, read back, Haan, sealed on the dashboard ----
        before = dash.locator("#count-all").inner_text()
        speak_until_readback(run, op, "c1", wav_seconds(clips["c1"]), "b2", out)
        time.sleep(0.8)
        run.mark("b2_readback")
        run.rect("op_values", "op", op, "#values")
        run.rect("op_yesno", "op", op, "#yesno")
        time.sleep(6.0)  # let the actual Hindi read-back finish before Haan
        click(op, "#yes")
        run.mark("b2_haan")
        op.wait_for_selector("#saved:not([hidden])", timeout=30000)
        run.mark("b2_saved")
        run.rect("op_saved", "op", op, "#saved")
        time.sleep(1.2)
        dash.wait_for_function("b => document.querySelector('#count-all').textContent.trim() !== b", arg=before, timeout=20000)
        scroll_to(dash, "#log")
        run.mark("b2_dash_row")
        run.rect("dash_log_first", "dash", dash, "#log-body tr")
        run.rect("dash_log", "dash", dash, "#log")
        time.sleep(3.0)
        run.mark("b2_end")
        # register picks up the new row on reload
        reg.reload()
        reg.wait_for_selector("#stamp:not([hidden])", timeout=20000)
        run.mark("b2_reg_reload")
        run.rect("reg_stamp2", "reg", reg, "#stamp")
        scroll_to(dash, "#main", "start")  # dashboard back to the top for the next beat

        # ---- beat 3: spoken 210, then the dial photo -> needs review ----
        # (The photo is taken at the read-back: the screen is busy while a photo is being checked.)
        op.wait_for_selector("#mic:not([disabled])", timeout=20000)
        time.sleep(4.0)  # the saved note clears by itself
        before_review = dash.locator("#count-review").inner_text()
        speak_until_readback(run, op, "c2", wav_seconds(clips["c2"]), "b3", out)
        time.sleep(0.8)
        run.mark("b3_readback")
        run.rect("op_values3", "op", op, "#values")
        time.sleep(2.5)
        try:
            op.wait_for_selector("#dial-photo:not([disabled])", timeout=20000)
        except Exception:
            print("  dial button disabled; page state:", op.evaluate("document.body.dataset.state"))
            op.screenshot(path=str(out / "debug_op.png"))
            raise
        ensure_visible(op, "#dial-photo")
        x, y = centre(op, "#dial-photo")
        glide(op, x, y)
        time.sleep(0.4)
        try:
            with op.expect_file_chooser(timeout=3000) as fc:
                op.mouse.click(x, y)
            fc.value.set_files(a.dial)
        except Exception:
            # The native chooser is not part of the recording anyway: hand the file to the same input.
            print("  file chooser did not open; setting the file on the input. Button state:",
                  op.evaluate("[document.querySelector('#dial-photo').disabled, document.body.dataset.state, scrollY]"))
            op.screenshot(path=str(out / "debug_chooser.png"))
            op.set_input_files("#dial-file", a.dial)
        run.mark("b3_photo")
        time.sleep(0.6)
        run.rect("op_witness", "op", op, "#witness-message")
        run.mark("b3_wait_start")  # the dial check: 10 to 45 s, the edit cuts it
        op.wait_for_function("(() => { const m = document.querySelector('#witness-message'); return m && !m.hidden && !/Checking dial/.test(m.textContent) && !document.querySelector('#yes').disabled; })()", timeout=150000)
        run.mark("b3_wait_end")
        time.sleep(0.6)
        run.rect("op_witness2", "op", op, "#witness-message")
        run.texts["witness"] = op.locator("#witness-message").inner_text()
        print("  witness message:", run.texts["witness"])
        time.sleep(3.0)
        click(op, "#yes")
        run.mark("b3_haan")
        op.wait_for_selector("#saved:not([hidden])", timeout=30000)
        run.mark("b3_saved")
        time.sleep(1.0)
        dash.wait_for_function("b => document.querySelector('#count-review').textContent.trim() !== b", arg=before_review, timeout=20000)
        run.mark("b3_dash_review")
        run.rect("dash_kpi_review", "dash", dash, ".review-link")
        time.sleep(2.2)

        # ---- beat 4: supervisor accepts the dial reading ----
        scroll_to(dash, "#review-section")
        run.mark("b4_start")
        run.rect("dash_review_item", "dash", dash, "#review .rq")
        time.sleep(2.0)
        click(dash, "#review .rq input[name=reviewer]")
        dash.keyboard.type(a.reviewer, delay=90)
        time.sleep(0.5)
        run.rect("dash_review_buttons", "dash", dash, "#review .rq form")
        dash.locator("#review .rq button", has_text="Use dial").first.scroll_into_view_if_needed()
        click(dash, "#review .rq button:has-text('Use dial')")
        run.mark("b4_clicked")
        dash.wait_for_selector("#review .rq .chip--seal", timeout=20000)
        time.sleep(0.5)
        run.mark("b4_cleared")
        run.rect("dash_review_cleared", "dash", dash, "#review .rq")
        time.sleep(2.5)
        scroll_to(dash, ".today-section")
        run.mark("b4_charts")
        run.rect("dash_charts", "dash", dash, ".today-section")
        time.sleep(3.0)

        # ---- beat 5: the register shows the sealed chain ----
        reg.reload()
        reg.wait_for_selector("#stamp:not([hidden])", timeout=20000)
        time.sleep(1.0)
        run.mark("b5_register")
        run.rect("reg_stamp3", "reg", reg, "#stamp")
        run.rect("reg_head", "reg", reg, "#head")
        run.rect("reg_seal_status", "reg", reg, "#seal-status")
        time.sleep(1.5)
        glide(reg, 640, 300)
        scroll_to(reg, "#review-register")
        run.mark("b5_reviews")
        run.rect("reg_reviews", "reg", reg, "#review-register")
        time.sleep(2.5)
        reg.evaluate("document.querySelector('#seal-status').scrollIntoView({behavior:'smooth', block:'center'})")
        time.sleep(1.2)
        run.mark("b5_seal")
        run.rect("reg_seal_status2", "reg", reg, "#seal-status")
        time.sleep(3.0)
        run.mark("b5_end")

        # ---- extra: the record detail card on the sealed row, and the shift handover ----
        scroll_to(dash, "#log")
        time.sleep(0.6)
        run.mark("card_start")
        click(dash, "#log-body tr:first-child .record-button")
        dash.wait_for_selector("#record-dialog[open]", timeout=10000)
        time.sleep(0.8)
        run.mark("card_open")
        run.rect("dash_record_card", "dash", dash, "#record-dialog")
        time.sleep(3.2)
        dash.locator("#record-dialog [data-close]").click()
        time.sleep(0.6)
        run.mark("card_end")
        scroll_to(dash, "#handover")
        time.sleep(0.5)
        run.mark("handover_start")
        run.rect("dash_handover", "dash", dash, "#handover")
        click(dash, "#handover-write")
        try:
            dash.wait_for_selector("#handover-result:not([hidden])", timeout=60000)
        except Exception:
            print("  handover result did not show in 60 s")
        time.sleep(0.5)
        run.mark("handover_done")
        run.rect("dash_handover_result", "dash", dash, "#handover")
        time.sleep(3.5)
        run.mark("handover_end")

        # ---- beat 7: Ask Gawah (typed question, answer from the records) ----
        scroll_to(dash, "#analyst")
        run.mark("ask_start")
        click(dash, "#analyst-question")
        dash.keyboard.type(a.question, delay=55)
        time.sleep(0.5)
        run.rect("dash_ask_form", "dash", dash, "#analyst-form")
        click(dash, "#analyst-submit")
        run.mark("ask_wait_start")
        dash.wait_for_selector("#analyst-result:not([hidden])", timeout=90000)
        time.sleep(0.5)
        run.mark("ask_wait_end")
        run.rect("dash_ask_answer", "dash", dash, "#analyst-result")
        run.rect("dash_ask", "dash", dash, "#analyst")
        run.texts["answer"] = dash.locator("#analyst-answer").inner_text()
        print("  answer:", run.texts["answer"][:200])
        time.sleep(4.5)
        run.mark("ask_end")

        # ---- beat 6: tamper (optional, local database only) ----
        if a.tamper:
            scroll_to(dash, "#main", "start")
            time.sleep(1.5)
            run.mark("tamper_start")
            run.rect("dash_seal_chip2", "dash", dash, "#seal-chip")
            print("  chip before:", dash.locator("#seal-chip").inner_text())
            time.sleep(2.0)
            db = Path(a.data_dir) / "bolo.db"
            con = sqlite3.connect(db)
            con.execute("UPDATE rows SET temperature_c=175 WHERE id=(SELECT max(id) FROM rows)")
            con.commit()
            con.close()
            run.mark("tamper_edit")
            dash.wait_for_function("/broken/i.test(document.querySelector('#seal-chip').textContent)", timeout=15000)
            run.mark("tamper_broken")
            run.rect("dash_seal_chip3", "dash", dash, "#seal-chip")
            run.texts["chip_after"] = dash.locator("#seal-chip").inner_text()
            print("  chip after:", run.texts["chip_after"])
            time.sleep(3.5)
            run.mark("tamper_end")
        run.mark("end")
        time.sleep(1.0)

        videos = {}
        for name, ctx, page in (("op", octx, op), ("dash", dctx, dash), ("reg", rctx, reg)):
            path = page.video.path()
            ctx.close()
            videos[name] = str(Path(path))
        browser.close()

    audio_path = out / "live.wav"
    segments = write_live_audio(audio_path, run.packets)
    meta = dict(texts=run.texts, marks=run.marks, rects=run.rects, offsets=run.created, videos=videos,
                audio=dict(file=str(audio_path), rate=24000, segments=segments), speech=run.speech,
                phone=PHONE, desk=DESK, base=a.base)
    (out / "timeline.json").write_text(json.dumps(meta, indent=1))
    print("wrote", out / "timeline.json")


if __name__ == "__main__":
    main()
