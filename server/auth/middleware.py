"""Works out who is calling and sets request.state.factory_id / user_id / role (and a few extras) on every HTTP and
WebSocket request. Nothing here refuses a request: refusing is require_role's job, route by route.

Who the caller is:
- a valid session cookie: that person, in their own factory, with the role stored in the database;
- else a valid device cookie (a shared phone a supervisor set up): role "device", that factory;
- else nobody: the demo factory, role "demo" while GAWAH_AUTH_REQUIRED is off, else "anonymous".
A request marked demo (the /demo page, /api/demo/*, or the X-Gawah-Demo: 1 header the embedded screens send) is
always the demo factory with role "demo" (or "anonymous" when auth is required and GAWAH_DEMO_PUBLIC=0), whoever
is signed in, so real data never shows up in /demo."""
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.requests import cookie_parser

from ..store import accounts
from . import settings, tokens

DEMO_ROLE, ANON_ROLE = "demo", "anonymous"


def is_demo_scope(path: str, headers) -> bool:
    return path == "/demo" or path.startswith("/demo/") or path.startswith("/api/demo/") \
        or headers.get("x-gawah-demo", "").strip() == "1"


def _anonymous(demo_scope: bool) -> str:
    if not settings.auth_required():
        return DEMO_ROLE
    return DEMO_ROLE if demo_scope and settings.demo_public() else ANON_ROLE


def resolve(headers, path: str) -> dict:
    """Blocking (reads the accounts tables only when a cookie is present), so the middleware runs it in a thread."""
    cookies = cookie_parser(headers.get("cookie", "")) if headers.get("cookie") else {}
    demo_scope = is_demo_scope(path, headers)
    state = {"factory_id": settings.DEMO_FACTORY_ID, "user_id": None, "role": _anonymous(demo_scope),
             "user_name": None, "csrf": None, "device_id": None, "demo_scope": demo_scope, "auth_kind": None}

    nonce = tokens.verify("csrf", cookies.get(settings.CSRF_COOKIE))
    if nonce:
        state["csrf"] = nonce.get("n")

    session = tokens.verify("session", cookies.get(settings.SESSION_COOKIE))
    if session:
        user = accounts.get_user(str(session.get("uid", "")))
        if (user and user["active"] and user["factory_id"] == session.get("fid")
                and user["session_version"] == session.get("sv")):
            state["csrf"] = session.get("csrf")
            state["auth_kind"] = "session"
            if not demo_scope:
                state.update(factory_id=user["factory_id"], user_id=user["id"], role=user["role"],
                             user_name=user["name"])
            else:
                state["role"] = DEMO_ROLE if (not settings.auth_required() or settings.demo_public()) else ANON_ROLE
            return state

    device = tokens.verify("device", cookies.get(settings.DEVICE_COOKIE))
    if device:
        row = accounts.get_device(str(device.get("did", "")))
        if row and not row["revoked"] and row["factory_id"] == device.get("fid"):
            state["csrf"] = device.get("csrf")
            state["auth_kind"] = "device"
            if not demo_scope:
                state.update(factory_id=row["factory_id"], role="device", device_id=row["id"])
    return state


class AuthMiddleware:
    """Pure ASGI, like BodyLimitMiddleware, so it never buffers a body."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            settings.require_startup_secret()
        elif scope["type"] in ("http", "websocket"):
            headers = Headers(scope=scope)
            try:
                found = await run_in_threadpool(resolve, headers, scope["path"])
            except Exception:  # a broken accounts table must not take the logbook down: act as nobody
                import logging
                logging.getLogger("gawah.auth").exception("could not resolve the caller")
                found = {"factory_id": settings.DEMO_FACTORY_ID, "user_id": None, "role": _anonymous(False),
                         "user_name": None, "csrf": None, "device_id": None, "demo_scope": False, "auth_kind": None}
            scope.setdefault("state", {}).update(found)
        await self.app(scope, receive, send)
