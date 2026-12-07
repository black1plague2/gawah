"""Structured JSON logs and a request ID on every request.

One JSON object per line on stderr, so Cloud Run Logging can filter on any field. Nothing here ever writes a request
or response body, an audio chunk, a prompt, a cookie or a credential. Fields whose names look sensitive are replaced,
and secret-shaped text (API keys, bearer tokens) is scrubbed from every message as a second line of defence."""
import json
import logging
import re
import sys
import time
import traceback
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone

from starlette.datastructures import MutableHeaders

request_id_var: ContextVar[str] = ContextVar("gawah_request_id", default="")
log = logging.getLogger("gawah.request")

SENSITIVE_KEYS = {"password", "pin", "token", "secret", "authorization", "cookie", "api_key", "apikey", "key",
                  "audio", "prompt", "instruction", "transcript", "credentials", "body"}
_SECRET_TEXT = re.compile(
    r"(AIza[0-9A-Za-z_\-]{20,}|ya29\.[0-9A-Za-z_\-]+|Bearer\s+[0-9A-Za-z._\-~+/=]+"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|(?i:\b(?:password|passwd|pin|secret|token|api[_-]?key|authorization)\s*[=:]\s*)[^\s,;&\"']+)")
_ID_OK = re.compile(r"^[A-Za-z0-9._\-]{8,64}$")
MAX_FIELD = 300


def redact(text: str) -> str:
    return _SECRET_TEXT.sub("[redacted]", text)


def _clean(value):
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return redact(str(value))[:MAX_FIELD]


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {"ts": datetime.fromtimestamp(record.created, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
                "severity": record.levelname, "logger": record.name, "msg": _clean(record.getMessage())}
        request_id = request_id_var.get()
        if request_id:
            data["request_id"] = request_id
        for key, value in (getattr(record, "fields", None) or {}).items():
            data[key] = "[redacted]" if key.lower() in SENSITIVE_KEYS else _clean(value)
        if record.exc_info:
            data["exc_type"] = record.exc_info[0].__name__
            data["traceback"] = redact("".join(traceback.format_exception(*record.exc_info)))[-3000:]
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def log_event(logger: logging.Logger, level: int, event: str, **fields) -> None:
    """logger.log with structured fields: log_event(log, logging.INFO, "backup_done", bytes=123)."""
    logger.log(level, event, extra={"fields": fields})


def configure_logging() -> None:
    """Idempotent. Adds one JSON handler to the root logger and leaves any other handler (pytest's, for one) alone."""
    root = logging.getLogger()
    if not any(getattr(h, "_gawah_json", False) for h in root.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JsonFormatter())
        handler._gawah_json = True
        root.addHandler(handler)
    if root.level == logging.WARNING:  # still the Python default: nobody chose a level
        root.setLevel(logging.INFO)
    # The request line below replaces uvicorn's plain-text access log, so each request is logged once.
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False


def _request_id(scope) -> str:
    for name, value in scope.get("headers", ()):
        if name == b"x-request-id":
            candidate = value.decode("latin-1")
            if _ID_OK.match(candidate):
                return candidate
    return uuid.uuid4().hex


class RequestContextMiddleware:
    """Pure ASGI (also covers WebSockets). Gives the request an ID (a valid X-Request-ID from the caller is kept),
    returns it in the X-Request-ID header, makes it available to every log line, and logs one line per request:
    method, path without the query string, status, duration. The usage meter reads the factory from the same scope."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        from . import usage  # late: usage imports the store, which imports config

        request_id = _request_id(scope)
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        id_token = request_id_var.set(request_id)
        usage_token = usage.bind(state)
        started = time.perf_counter()
        seen = {"status": None}

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                seen["status"] = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            elif message["type"] == "websocket.close":
                seen["status"] = message.get("code", 1000)
            await send(message)

        failed = False
        try:
            await self.app(scope, receive, send_with_id)
        except Exception as error:
            failed = True
            log_event(log, logging.ERROR, "request_failed", method=scope.get("method", "WS"), path=scope["path"],
                      error=type(error).__name__, factory_id=state.get("factory_id", "default"))
            raise
        finally:
            kind = "http" if scope["type"] == "http" else "websocket"
            log_event(log, logging.ERROR if failed else logging.INFO, "request", kind=kind,
                      method=scope.get("method", "WS"), path=scope["path"],
                      status=seen["status"] if not failed else 500,
                      duration_ms=round((time.perf_counter() - started) * 1000),
                      factory_id=state.get("factory_id", "default"))
            usage.unbind(usage_token)
            request_id_var.reset(id_token)
