import mimetypes
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi.middleware.gzip import GZipMiddleware
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import auth, config, obs
from .accuracy import consent as accuracy_consent, routes as routes_accuracy
from .api.body_limit import BodyLimitMiddleware
from .store import backup
from .api import (routes_analyst, routes_config, routes_demo, routes_downtime, routes_events, routes_export, routes_parse,
                  routes_registers, routes_rows, routes_savings, routes_seal, ws_live)


@asynccontextmanager
async def lifespan(app):
    obs.configure_logging()
    # Here, not in a middleware: uvicorn only exits on a failure inside the app's own startup step.
    auth.settings.require_startup_secret()
    config.live_configured()
    async with backup.lifespan_hook():  # restore on boot, back up every 5 min and at shutdown
        accuracy_consent.purge_expired()  # after the restore, so it can't create a fresh database first
        yield


app = FastAPI(title="Gawah", version=routes_config.VERSION, lifespan=lifespan)
app.add_middleware(BodyLimitMiddleware)  # innermost: its 413 still gets gzip and the security headers
app.add_middleware(GZipMiddleware, minimum_size=1000)  # HTTP only; the WebSocket is untouched
app.add_middleware(obs.RequestContextMiddleware)  # outermost: a request ID on every response and log line
from .api.routes_witness import router as witness_router; app.include_router(witness_router); from .api.routes_branding import router as branding_router; app.include_router(branding_router)
for module in (routes_analyst, routes_config, routes_demo, routes_parse, routes_rows, routes_events, routes_export,
               routes_downtime, routes_savings, routes_seal, routes_registers, routes_accuracy):
    app.include_router(module.router)
app.include_router(ws_live.router)
from .api import routes_usage; app.include_router(routes_usage.router)
auth.install(app)  # sign-in, people, shared-phone picker; middleware sets request.state (see server/auth/README.md)
from .drafting import routes as routes_drafting; app.include_router(routes_drafting.router)
from .pack import routes as routes_pack; routes_pack.install(app)  # before studio: /setup/import must win over its /setup static mount
from .studio import routes as routes_studio; routes_studio.install(app)
from .owner import routes as routes_owner; routes_owner.install(app)
from .worker import routes as routes_worker; routes_worker.install(app)


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, exc: RequestValidationError):
    """Malformed bodies (wrong type, missing field) use the same error shape as every other error."""
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
    return JSONResponse(status_code=422, content={"error": "invalid_request", "message": f"{where}: {first.get('msg', 'invalid')}"})

# Report-Only first: check the console on /, /operator, /dashboard, /audit, /demo before enforcing. The hashes are
# computed at startup from the inline <script> and <style> blocks of every page under web/, so they cannot drift.
def inline_block_hashes(web_dir) -> tuple[list[str], list[str]]:
    import base64, hashlib, re
    scripts, styles = set(), set()
    for page in Path(web_dir).rglob("*.html"):
        html = page.read_text(encoding="utf-8")
        for tag, found in (("script", scripts), ("style", styles)):
            for attrs, body in re.findall(rf"<{tag}\b([^>]*)>(.*?)</{tag}>", html, re.S | re.I):
                if tag == "script" and re.search(r"\bsrc\s*=", attrs):
                    continue
                if body.strip():
                    found.add("'sha256-" + base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode() + "'")
    return sorted(scripts), sorted(styles)


def build_csp_report_only(web_dir) -> str:
    scripts, styles = inline_block_hashes(web_dir)
    return ("default-src 'self'; "
            f"script-src 'self' {' '.join(scripts)}; "
            f"style-src 'self' {' '.join(styles)}; "
            "img-src 'self' data: blob:; media-src 'self' blob: data:; font-src 'self'; connect-src 'self'; "
            "frame-src 'self'; frame-ancestors 'self'; worker-src 'self' blob:; object-src 'none'; "
            "base-uri 'none'; form-action 'self'")


CSP_REPORT_ONLY = build_csp_report_only(config.WEB_DIR)
SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff",
                    "X-Frame-Options": "SAMEORIGIN",  # /demo embeds /operator and /dashboard in same-origin iframes.
                    "Referrer-Policy": "no-referrer",
                    "Strict-Transport-Security": "max-age=31536000",
                    "Permissions-Policy": "camera=(self), microphone=(self), geolocation=()",
                    "Content-Security-Policy-Report-Only": CSP_REPORT_ONLY}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers[name] = value
    # Without this, browsers guess how long to keep pages, scripts and styles, so after an update a phone can mix
    # new pages with old styles. "no-cache" still keeps the copy, but checks it first (a cheap 304 when unchanged).
    if "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-cache"
    return response


WEB = config.WEB_DIR


@app.get("/", include_in_schema=False)
def home_page(request: Request):
    # Old operator links (/?tester=1) keep working: the operator screen moved to /operator.
    if "tester" in request.query_params:
        return RedirectResponse("/operator?tester=1", status_code=307)
    return FileResponse(WEB / "site" / "home.html")


@app.get("/operator", include_in_schema=False)
def operator_page():
    return FileResponse(WEB / "operator.html")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Served from the root so its scope is the whole site; the file lives with the operator code.
    return FileResponse(WEB / "station" / "sw.js", media_type="text/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@app.get("/tour", include_in_schema=False)
def tour_start():
    return RedirectResponse("/operator?tour=1", status_code=307)


@app.get("/dashboard", include_in_schema=False)
def dashboard_page():
    return FileResponse(WEB / "dashboard.html")


@app.get("/demo", include_in_schema=False)
def demo_page():
    return FileResponse(WEB / "demo.html")


@app.get("/audit", include_in_schema=False)
def audit_page():
    return FileResponse(WEB / "audit.html")


@app.get("/accuracy", include_in_schema=False)
def accuracy_page(request: Request):
    if blocked := auth.page_guard(request, "owner", "supervisor"):
        return blocked
    return FileResponse(WEB / "accuracy" / "accuracy.html")


# The slim image has no system MIME table, so the sample clips went out as application/octet-stream.
mimetypes.add_type("audio/mp4", ".m4a")
mimetypes.add_type("font/woff2", ".woff2")
for prefix in ("shared", "station", "dashboard", "samples", "audit", "accuracy"):
    app.mount(f"/{prefix}", StaticFiles(directory=WEB / prefix), name=prefix)
app.mount("/audio", StaticFiles(directory=config.data_dir() / "audio"), name="audio")
