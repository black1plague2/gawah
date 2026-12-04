"""One-command post-deploy check.
Usage: python smoke.py <https base> [--live WAV] [--dial JPG] [--analyst] [--expect-video]
Prints one PASS/FAIL line per check (with timing) and exits 1 if any check fails.
Creates no rows unless --live is given."""
import argparse, asyncio, os, re, sys, time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

PAGES = ("/", "/demo", "/operator", "/dashboard", "/audit", "/tour")


class _Assets(HTMLParser):
    def __init__(self):
        super().__init__(); self.urls = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and a.get("src"):
            self.urls.append(a["src"])
        elif tag == "link" and a.get("href") and "stylesheet" in (a.get("rel") or "").lower():
            self.urls.append(a["href"])


class Smoke:
    def __init__(self, client, base):
        self.client, self.base = client, base.rstrip("/")
        self.failed = 0

    def report(self, name, ok, detail, t0):
        self.failed += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  {name}  ({time.perf_counter() - t0:.2f}s)  {detail}", flush=True)
        return ok

    def check(self, name, fn):
        t0 = time.perf_counter()
        try:
            ok, detail = fn()
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        return self.report(name, ok, detail, t0)

    def get(self, path, **kw):
        return self.client.get(self.base + path, **kw)

    def health(self):
        r = self.get("/api/health")
        return r.status_code == 200 and r.json().get("status") == "ok", f"HTTP {r.status_code}"

    def config(self, expect_video):
        r = self.get("/api/config")
        live = r.json().get("engines", {}).get("live", {})
        ok = r.status_code == 200 and live.get("configured") is True
        detail = f"live={live}"
        if expect_video:
            ok = ok and live.get("video") is True
        return ok, detail

    def seal(self):
        r = self.get("/api/seal/verify")
        body = r.json()
        self.checked = body.get("checked")
        return r.status_code == 200 and body.get("ok") is True, f"ok={body.get('ok')} checked={body.get('checked')}"

    def page(self, path):
        r = self.get(path)
        ctype = r.headers.get("content-type", "")
        ok = r.status_code == 200 and ctype.startswith("text/html")
        bad = []
        if ok:
            parser = _Assets(); parser.feed(r.text)
            host = urlparse(self.base).netloc
            for ref in dict.fromkeys(parser.urls):
                url = urljoin(self.base + path, ref)
                if urlparse(url).netloc != host:
                    continue
                a = self.client.get(url)
                if a.status_code != 200:
                    bad.append(f"{urlparse(url).path}={a.status_code}")
        detail = f"HTTP {r.status_code} {ctype.split(';')[0]}" + (f" missing assets: {', '.join(bad)}" if bad else "")
        return ok and not bad, detail

    def live(self, wav):
        before = self.checked
        wss = re.sub(r"^http", "ws", self.base)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import live_e2e
        res = asyncio.run(live_e2e.main(wav, "oven-line", "Haan", base=wss))
        row = res.get("saved") or {}
        if not res["draft_complete"]:
            return False, "no complete draft"
        if not row.get("seal_hash"):
            return False, "no saved row with seal_hash"
        r = self.get("/api/seal/verify").json()
        ok = r.get("ok") is True and before is not None and r.get("checked") == before + 1
        return ok, f"seal_hash={row['seal_hash'][:12]} checked {before} -> {r.get('checked')}"

    def dial(self, jpg):
        with open(jpg, "rb") as f:
            data = f.read()
        r = self.client.post(self.base + "/api/witness", files={"file": ("dial.jpg", data, "image/jpeg")},
                             data={"station_id": "oven-line"}, timeout=120)
        body = r.json()
        ok = r.status_code == 200 and body.get("status") in ("none", "unreadable") and bool(body.get("witness_id"))
        return ok, f"HTTP {r.status_code} status={body.get('status')} reading={body.get('reading')}"

    def analyst(self):
        r = self.client.post(self.base + "/api/analyst", json={"question": "Which records need review today?"}, timeout=120)
        body = r.json() if r.status_code == 200 else {}
        return r.status_code == 200 and bool(body.get("answer")), f"HTTP {r.status_code}"


def run(client, base, live=None, dial=None, analyst=False, expect_video=False):
    s = Smoke(client, base)
    s.checked = None
    s.check("health", s.health)
    s.check("config", lambda: s.config(expect_video))
    s.check("seal", s.seal)
    for p in PAGES:
        s.check(f"page {p}", lambda p=p: s.page(p))
    if live:
        s.check("live save", lambda: s.live(live))
    if dial:
        s.check("dial witness", lambda: s.dial(dial))
    if analyst:
        s.check("analyst", s.analyst)
    print(f"{'ALL PASS' if not s.failed else str(s.failed) + ' FAILED'}")
    return 1 if s.failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("base"); ap.add_argument("--live"); ap.add_argument("--dial")
    ap.add_argument("--analyst", action="store_true"); ap.add_argument("--expect-video", action="store_true")
    a = ap.parse_args(argv)
    with httpx.Client(timeout=30, follow_redirects=True) as c:
        return run(c, a.base, a.live, a.dial, a.analyst, a.expect_video)


if __name__ == "__main__":
    sys.exit(main())
