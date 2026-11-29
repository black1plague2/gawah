import mimetypes

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import config, routes_config, routes_events, routes_export, routes_parse, routes_rows, routes_stt, routes_tts

app = FastAPI(title="Bolo Line", version=routes_config.VERSION)
for module in (routes_config, routes_parse, routes_rows, routes_stt, routes_tts, routes_events, routes_export):
    app.include_router(module.router)


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, exc: RequestValidationError):
    """Malformed bodies (wrong type, missing field) use the same error shape as every other error."""
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
    return JSONResponse(status_code=422, content={"error": "invalid_request", "message": f"{where}: {first.get('msg', 'invalid')}"})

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


def _site_page(name: str):
    return lambda: FileResponse(WEB / "site" / f"{name}.html")


for _name in ("how-it-works", "use-cases", "owners", "languages", "try", "faq"):
    app.add_api_route(f"/{_name}", _site_page(_name), methods=["GET"], include_in_schema=False)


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
for prefix in ("shared", "station", "dashboard", "vendor", "samples", "audit"):
    app.mount(f"/{prefix}", StaticFiles(directory=WEB / prefix), name=prefix)
app.mount("/audio", StaticFiles(directory=config.data_dir() / "audio"), name="audio")
