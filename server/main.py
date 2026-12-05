import mimetypes
from contextlib import asynccontextmanager

from fastapi.middleware.gzip import GZipMiddleware
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .api.body_limit import BodyLimitMiddleware
from .api import (routes_analyst, routes_config, routes_demo, routes_downtime, routes_events, routes_export, routes_parse,
                  routes_rows, routes_savings, routes_seal, ws_live)


@asynccontextmanager
async def lifespan(app):
    config.live_configured()
    yield


app = FastAPI(title="Gawah", version=routes_config.VERSION, lifespan=lifespan)
app.add_middleware(BodyLimitMiddleware)  # innermost: its 413 still gets gzip and the security headers
app.add_middleware(GZipMiddleware, minimum_size=1000)  # HTTP only; the WebSocket is untouched
from .api.routes_witness import router as witness_router; app.include_router(witness_router)
for module in (routes_analyst, routes_config, routes_demo, routes_parse, routes_rows, routes_events, routes_export,
               routes_downtime, routes_savings, routes_seal):
    app.include_router(module.router)
app.include_router(ws_live.router)


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, exc: RequestValidationError):
    """Malformed bodies (wrong type, missing field) use the same error shape as every other error."""
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
    return JSONResponse(status_code=422, content={"error": "invalid_request", "message": f"{where}: {first.get('msg', 'invalid')}"})

# Report-Only first: check the console on /, /operator, /dashboard, /audit, /demo before enforcing. The hashes cover
# the inline snippets in operator.html, dashboard.html and demo.html; recompute them if those are edited.
CSP_REPORT_ONLY = ("default-src 'self'; "
                   "script-src 'self' 'sha256-eZWAD1RUAZx6eaSfHJUd3yn9813RZvr20ikazHAuPYk=' "
                   "'sha256-zDhCM4KsGp53LXWDDrtsFk1T9Q8kWyfhHZP6wXdkc8s=' 'sha256-lFOtZus0Pe973WMFGfuQ9ge0btERuyht/UOWgCB5xiQ='; "
                   "style-src 'self' 'sha256-/S49LGaOMN8fCjINVFAdgz4Z4472tZcrvM9m55nSc9Q='; "
                   "img-src 'self' data: blob:; media-src 'self' blob: data:; font-src 'self'; connect-src 'self'; "
                   "frame-src 'self'; frame-ancestors 'self'; worker-src 'self' blob:; object-src 'none'; "
                   "base-uri 'none'; form-action 'self'")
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


# The slim image has no system MIME table, so the sample clips went out as application/octet-stream.
mimetypes.add_type("audio/mp4", ".m4a")
mimetypes.add_type("font/woff2", ".woff2")
for prefix in ("shared", "station", "dashboard", "samples", "audit"):
    app.mount(f"/{prefix}", StaticFiles(directory=WEB / prefix), name=prefix)
app.mount("/audio", StaticFiles(directory=config.data_dir() / "audio"), name="audio")
