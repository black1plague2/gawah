"""Signed cookie values: base64url(JSON payload) + "." + HMAC-SHA256. The cookie kind is part of what is signed, so a
device cookie can never be replayed as a session cookie. Any change to the value, wrong kind, or an expired time is
refused (verify returns None)."""
import base64
import hashlib
import hmac
import json
import secrets
import time

from . import settings


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(kind: str, body: str) -> bytes:
    key = hmac.new(settings.session_secret(), b"gawah-cookie-v1", hashlib.sha256).digest()
    return hmac.new(key, f"{kind}.{body}".encode("ascii"), hashlib.sha256).digest()


def new_nonce() -> str:
    return secrets.token_urlsafe(24)


def sign(kind: str, payload: dict, ttl: int, now: float | None = None) -> str:
    body = _b64(json.dumps({**payload, "k": kind, "exp": int((now or time.time()) + ttl)},
                           separators=(",", ":"), sort_keys=True).encode("utf-8"))
    return f"{body}.{_b64(_mac(kind, body))}"


def verify(kind: str, token: str | None, now: float | None = None) -> dict | None:
    if not token or token.count(".") != 1 or len(token) > 2048:
        return None
    body, mac = token.split(".")
    try:
        if not hmac.compare_digest(_unb64(mac), _mac(kind, body)):
            return None
        payload = json.loads(_unb64(body))
    except (ValueError, TypeError, UnicodeError):
        return None
    if not isinstance(payload, dict) or payload.get("k") != kind or payload.get("exp", 0) < (now or time.time()):
        return None
    return payload
