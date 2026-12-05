"""Record the operator's Show dial flow on a real Gawah service, for the v5 cut.

The page's normal paths run unchanged: the camera is the real d10 dial photo drawn into a canvas with
a slow handheld drift (Chrome's fake camera, nothing else), and the mic is the real r14 worker clip,
both fed by replacing getUserMedia as ops/video/record.py does. Live's words, the read-back and the dial
result come from the service. Ends by tapping Nahi so no demo record is saved.

Usage: python record_showdial.py <base-url> <r14.wav> <d10.jpg> <out-dir>
"""
import json, sys, time, wave
from pathlib import Path
from playwright.sync_api import sync_playwright

base, wav, jpg, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
PHONE = dict(w=390, h=1200)

MEDIA_JS = """
(() => {
  const orig = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  window.__clipEnded = false;
  navigator.mediaDevices.getUserMedia = async (c) => {
    if (c && c.video && !c.audio) {
      const img = new Image(); img.src = '/__media/dial.jpg'; await img.decode();
      const cv = document.createElement('canvas'); cv.width = 1280; cv.height = 960;
      const g = cv.getContext('2d'); const t0 = performance.now();
      const draw = () => {
        const t = (performance.now() - t0) / 1000;
        // Start a little far and drifting, settle closer: like a hand bringing the phone in.
        const z = 1.05 + Math.min(t, 4) * 0.08 + 0.01 * Math.sin(t * 1.7);
        const dx = 30 * Math.sin(t * 0.9) * Math.max(0, 1 - t / 5), dy = 18 * Math.cos(t * 1.3) * Math.max(0, 1 - t / 5);
        const w = cv.width * z, h = w * img.height / img.width;
        g.fillStyle = '#222'; g.fillRect(0, 0, cv.width, cv.height);
        g.drawImage(img, (cv.width - w) / 2 + dx, (cv.height - h) / 2 + dy, w, h);
        requestAnimationFrame(draw);
      };
      draw();
      return cv.captureStream(30);
    }
    if (!c || !c.audio || !window.__clip) return orig(c);
    const ctx = new AudioContext(); await ctx.resume();
    const buf = await ctx.decodeAudioData(await (await fetch('/__media/clip.wav')).arrayBuffer());
    const src = ctx.createBufferSource(); src.buffer = buf;
    const dest = ctx.createMediaStreamDestination(); src.connect(dest);
    src.onended = () => { window.__clipEnded = true; };
    src.start(ctx.currentTime + 0.6);
    return dest.stream;
  };
})();
"""

t0 = time.monotonic()
marks, said = {}, []
def mark(n):
    marks[n] = round(time.monotonic() - t0, 3); print(f"[{marks[n]:6.2f}] {n}", flush=True)

def frame(payload):
    if isinstance(payload, bytes): return
    try: m = json.loads(payload)
    except ValueError: return
    if m.get("type") in ("transcript_out", "transcript_in", "draft", "witness", "error"):
        said.append({"at": round(time.monotonic() - t0, 3), "type": m.get("type"), "text": m.get("text") or m})

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream"])
    ctx = browser.new_context(viewport=dict(width=PHONE["w"], height=PHONE["h"]), record_video_dir=str(out / "raw"),
                              record_video_size=dict(width=PHONE["w"], height=PHONE["h"]), locale="en-IN",
                              permissions=["microphone", "camera"])
    ctx.add_init_script(MEDIA_JS)
    files = {"dial.jpg": (jpg.read_bytes(), "image/jpeg"), "clip.wav": (wav.read_bytes(), "audio/wav")}
    ctx.route("**/__media/*", lambda r: r.fulfill(body=files[r.request.url.rsplit("/", 1)[1]][0], content_type=files[r.request.url.rsplit("/", 1)[1]][1]))
    created = time.monotonic()
    op = ctx.new_page()
    op.on("websocket", lambda ws: ws.on("framereceived", frame))
    op.goto(base + "/operator")
    op.wait_for_selector("#mic:not([disabled])", timeout=30000)
    op.wait_for_function("document.querySelector('#engine-select')?.value === 'live'", timeout=15000)
    time.sleep(1.5)
    t0 = time.monotonic(); offset = t0 - created
    mark("start")
    op.locator("#show-dial").scroll_into_view_if_needed(); time.sleep(0.6)
    mark("showdial_click"); op.click("#show-dial")
    op.wait_for_selector("#dial-view:not([hidden])", timeout=10000); mark("view_open")
    time.sleep(3.0)
    # Speak the r14 line while the camera is open.
    op.evaluate("() => { window.__clip = 'r14'; window.__clipEnded = false; }")
    op.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})"); time.sleep(0.8)
    box = op.locator("#mic").bounding_box()
    op.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    mark("speak_start"); op.mouse.down(); time.sleep(1.0)
    dl = time.monotonic() + 20
    while time.monotonic() < dl and not op.evaluate("window.__clipEnded"): time.sleep(0.1)
    time.sleep(0.35); op.mouse.up(); mark("speak_end")
    try:
        op.wait_for_selector("#yesno:not([hidden])", timeout=35000); mark("readback")
    except Exception:
        mark("no_readback")
    # Wait for the dial result in #witness-message, then bring it into view.
    dl = time.monotonic() + 60; wm = ""
    while time.monotonic() < dl:
        wm = op.evaluate("(document.getElementById('witness-message')||{}).textContent||''")
        if "dikha raha" in wm or "saaf nahi" in wm or "nahi padh" in wm or "timed out" in wm: break
        time.sleep(0.5)
    print("WITNESS:", wm.encode("ascii", "replace").decode(), flush=True)
    op.locator("#witness-message").scroll_into_view_if_needed(); time.sleep(0.4)
    op.evaluate("window.scrollBy({top: 260, behavior: 'smooth'})")
    mark("dial_result"); time.sleep(3.0)
    op.screenshot(path=str(out / "end.png"))
    if op.locator("#yesno:not([hidden])").count():
        op.click("#no"); mark("nahi")
    time.sleep(1.5); mark("end")
    video = op.video.path()
    ctx.close(); browser.close()

(out / "showdial.json").write_text(json.dumps({"marks": marks, "offset": offset, "video": str(video), "said": said}, ensure_ascii=False, indent=1), encoding="utf-8")
print("video", video)
print("LIVE SAID:", " ".join(s["text"] for s in said if s["type"] == "transcript_out" and isinstance(s["text"], str)))
