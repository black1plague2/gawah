"""Auth settings, all read from the environment on every call so tests can change them."""
import logging
import os
import secrets
import threading

log = logging.getLogger("gawah.auth")

DEMO_FACTORY_ID = "default"  # the factory anonymous traffic acts as; tenancy falls back to the same id

SESSION_COOKIE = "gawah_session"
DEVICE_COOKIE = "gawah_device"
CSRF_COOKIE = "gawah_csrf"

OWNER_SESSION_SECONDS = 7 * 24 * 3600  # owner and supervisor
WORKER_SESSION_SECONDS = 12 * 3600     # one shift
DEVICE_SECONDS = 30 * 24 * 3600
CSRF_SECONDS = 24 * 3600

_secret_lock = threading.Lock()
_fallback_secret: bytes | None = None


def auth_required() -> bool:
    """GAWAH_AUTH_REQUIRED=1 turns sign-in on. Off (default): anonymous requests act as the demo factory."""
    return os.environ.get("GAWAH_AUTH_REQUIRED", "").strip().lower() in ("1", "true", "yes", "on")


def signup_open() -> bool:
    return os.environ.get("GAWAH_SIGNUP_OPEN", "1").strip().lower() not in ("0", "false", "no", "off")


def demo_public() -> bool:
    """With auth required, may anonymous visitors still use the demo factory (the /demo page)? Default yes."""
    return os.environ.get("GAWAH_DEMO_PUBLIC", "1").strip().lower() not in ("0", "false", "no", "off")


MIN_SECRET_LENGTH = 32


def _validate_secret_or_raise() -> bytes:
    configured = os.environ.get("GAWAH_SESSION_SECRET", "").strip()
    if len(configured) >= MIN_SECRET_LENGTH:
        return configured.encode("utf-8")
    reason = "missing" if not configured else f"shorter than {MIN_SECRET_LENGTH} characters"
    msg = (f"GAWAH_AUTH_REQUIRED is on, but GAWAH_SESSION_SECRET is {reason}. "
           f"Set GAWAH_SESSION_SECRET to at least {MIN_SECRET_LENGTH} characters.")
    log.critical(msg)
    raise RuntimeError(msg)


def require_startup_secret() -> None:
    """Refuse server startup when GAWAH_AUTH_REQUIRED is on without a 32+ char GAWAH_SESSION_SECRET."""
    if auth_required():
        _validate_secret_or_raise()
    else:
        session_secret()


def session_secret() -> bytes:
    """GAWAH_SESSION_SECRET, or a random per-process secret (sessions then end on restart; never in production)."""
    global _fallback_secret
    if auth_required():
        return _validate_secret_or_raise()
    configured = os.environ.get("GAWAH_SESSION_SECRET", "").strip()
    if configured:
        if len(configured) < MIN_SECRET_LENGTH:
            log.warning("GAWAH_SESSION_SECRET is shorter than 32 characters; use a long random value.")
        return configured.encode("utf-8")
    with _secret_lock:
        if _fallback_secret is None:
            _fallback_secret = secrets.token_bytes(32)
            log.warning("GAWAH_SESSION_SECRET is not set: using a random secret for this process. Everyone is "
                        "signed out on restart and several instances will not share sessions. Set it before a pilot.")
        return _fallback_secret


def cookie_secure(headers) -> bool:
    forced = os.environ.get("GAWAH_COOKIE_SECURE", "").strip().lower()
    if forced in ("1", "true", "yes", "on"):
        return True
    if forced in ("0", "false", "no", "off"):
        return False
    return headers.get("x-forwarded-proto", "").split(",")[-1].strip().lower() == "https"
