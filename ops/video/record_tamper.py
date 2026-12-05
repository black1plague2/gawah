"""Record an explicitly local seal-break demonstration, without calling Gemini.

Use a dedicated seeded scratch server whose app code matches gawah-release-2.3.
The resulting timeline is a --tamper-run input for narrated.py.
"""
import argparse
import json
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright
from record import DESK, PHONE, Run


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base")
    ap.add_argument("--out", required=True)
    ap.add_argument("--data-dir", required=True)
    args = ap.parse_args()
    if urlparse(args.base).hostname not in ("127.0.0.1", "localhost"):
        ap.error("tamper capture requires a local scratch server")
    db = Path(args.data_dir).resolve() / "bolo.db"
    if not db.is_file():
        ap.error("scratch server database must already exist")
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    run = Run(args)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width":1280,"height":800},
                                  record_video_dir=str(out / "raw"),
                                  record_video_size={"width":1280,"height":800})
        created = time.monotonic()
        page = ctx.new_page()
        page.goto(args.base + "/dashboard")
        page.wait_for_function("/intact/i.test(document.querySelector('#seal-chip').textContent)")
        run.t0 = time.monotonic()
        offset = run.t0 - created
        run.mark("start")
        run.mark("tamper_start")
        run.rect("dash_seal_chip2", "dash", page, "#seal-chip")
        time.sleep(3)
        with sqlite3.connect(db) as conn:
            conn.execute("UPDATE rows SET temperature_c=temperature_c+1 WHERE id=(SELECT max(id) FROM rows)")
        run.mark("tamper_edit")
        page.wait_for_function("/broken/i.test(document.querySelector('#seal-chip').textContent)", timeout=20000)
        run.mark("tamper_broken")
        run.rect("dash_seal_chip3", "dash", page, "#seal-chip")
        run.texts["chip_after"] = page.locator("#seal-chip").inner_text()
        time.sleep(5)
        run.mark("tamper_end")
        run.mark("end")
        video = page.video.path()
        ctx.close()
        browser.close()
    (out / "timeline.json").write_text(json.dumps(dict(
        base=args.base, label="Local tamper demonstration", marks=run.marks,
        texts=run.texts, rects=run.rects, offsets={"dash":offset}, videos={"dash":str(video)},
        phone=PHONE, desk=DESK), indent=2), encoding="utf-8")
    print("wrote", out / "timeline.json")


if __name__ == "__main__":
    main()
