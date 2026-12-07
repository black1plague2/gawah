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


def auth_error_handler(request: Request, exc: AuthError):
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
