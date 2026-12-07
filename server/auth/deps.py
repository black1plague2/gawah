"""FastAPI dependencies: require_role(...) and the CSRF check."""
import hmac
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse

from . import settings

SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
ROLES = ("owner", "supervisor", "worker")


class AuthError(Exception):
    def __init__(self, status: int, error: str, message: str):
        self.status, self.error, self.message = status, error, message


def wants_html(request: Request) -> bool:
    """A browser opening a page (not a script calling the API) asks for text/html."""
    return request.method == "GET" and "text/html" in request.headers.get("accept", "")


def forbidden_page():
    """The small friendly page a browser gets when its role may not open an HTML page (Hindi and English)."""
    from fastapi.responses import FileResponse

    from .. import config
    return FileResponse(config.WEB_DIR / "accounts" / "forbidden.html", status_code=403,
                        headers={"Cache-Control": "no-store"})


def auth_error_handler(request: Request, exc: AuthError):
    if exc.status == 403 and exc.error == "forbidden" and wants_html(request) and not request.url.path.startswith("/api/"):
        return forbidden_page()
    return JSONResponse(status_code=exc.status, content={"error": exc.error, "message": exc.message})


def check_csrf(request: Request) -> None:
    """For a state-changing request that carries cookies. The X-CSRF-Token header must equal the token the server
    gave this browser (inside its session or device cookie, or its own signed csrf cookie). A browser always sends an
    Origin header on cross-site POSTs; when it is present it must be this site."""
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is not None and urlsplit(origin).netloc != request.headers.get("host", ""):
        raise AuthError(403, "csrf", "Request came from another site")
    expected = getattr(request.state, "csrf", None)
    sent = request.headers.get("x-csrf-token", "")
    if not expected or not hmac.compare_digest(expected.encode(), sent.encode()):
        raise AuthError(403, "csrf", "Missing or wrong CSRF token. Reload the page and try again")


def page_guard(request: Request, *roles: str):
    """For an HTML page that only owners and supervisors have any use for. Returns None to serve it, or the answer to
    send instead: nobody signed in while sign-in is required goes to /signin, and a signed-in worker or station phone
    gets 403. With sign-in off (the demo) everything is served as before. The data behind the page is protected
    separately by require_role; this only stops the page itself being handed to strangers."""
    from fastapi.responses import RedirectResponse

    role = getattr(request.state, "role", "anonymous" if settings.auth_required() else "demo")
    if role == "demo" or role in roles:
        return None
    if role == "anonymous":
        return RedirectResponse("/signin", status_code=303, headers={"Cache-Control": "no-store"})
    if wants_html(request):
        return forbidden_page()
    return JSONResponse(status_code=403, content={"error": "forbidden", "message": "Your role cannot open this page"},
                        headers={"Cache-Control": "no-store"})


def reviewer_name(request: Request, posted: str | None) -> str:
    """Who gets the credit for a review. With sign-in required, the signed-in person: their display name and id from
    the session, whatever the request body says. Without it (demo and tests) there is nobody to ask, so the typed
    name is used as before. Capped at 60 characters, the width of the reviewer columns."""
    user_id = getattr(request.state, "user_id", None)
    if settings.auth_required() and user_id:
        uid = str(user_id)
        name = (getattr(request.state, "user_name", None) or "").strip() or "user"
        return f"{name[:max(1, 60 - len(uid) - 3)]} ({uid})"[:60]
    return (posted or "").strip()[:60]


def require_csrf(request: Request) -> None:
    check_csrf(request)


def require_role(*roles: str, csrf: bool = True):
    """Dependency: `Depends(require_role("owner", "supervisor"))`. Roles are exact (owner does not imply
    supervisor), so list every role that may call the route. The demo caller (role "demo": anonymous while
    GAWAH_AUTH_REQUIRED is off, or a /demo-scoped request) always passes, and only ever reaches the demo factory.
    "device" is a shared phone nobody has signed into yet. Unsafe methods also need a CSRF token unless csrf=False."""
    for role in roles:
        if role not in ROLES + ("device",):
            raise ValueError(f"unknown role: {role}")

    def dependency(request: Request) -> str:
        role = getattr(request.state, "role", "anonymous" if settings.auth_required() else "demo")
        if role == "demo":
            return role
        if role == "anonymous":
            raise AuthError(401, "auth_required", "Sign in first")
        if role not in roles:
            raise AuthError(403, "forbidden", "Your role cannot do this")
        if csrf:
            check_csrf(request)
        return role

    return dependency
