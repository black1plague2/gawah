"""Password and PIN hashing with scrypt (stdlib, memory-hard). The stored string carries its own parameters, so
they can be raised later and old hashes still verify. A PIN has only 10,000 values: the hash is a second line of
defence, the real protection is the lockout in throttle (5 wrong tries)."""
import base64
import hashlib
import hmac
import re
import secrets

N = 2 ** 15   # 32 MiB, roughly 60 ms. Tests lower this for speed.
R = 8
P = 1
MAXMEM = 128 * 1024 * 1024
MIN_PASSWORD = 8
MAX_PASSWORD = 128
PIN_RE = re.compile(r"^[0-9]{4}$")


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def hash_secret(secret: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(secret.encode("utf-8"), salt=salt, n=N, r=R, p=P, maxmem=MAXMEM, dklen=32)
    return f"scrypt${N}${R}${P}${_b64(salt)}${_b64(digest)}"


def verify_secret(secret: str, stored: str | None) -> bool:
    """False for a missing or malformed hash. Always does one scrypt run so timing does not tell a real account
    from a missing one."""
    try:
        scheme, n, r, p, salt, digest = (stored or "").split("$")
        if scheme != "scrypt":
            raise ValueError
        n, r, p = int(n), int(r), int(p)
        if n > 2 ** 20 or r > 32 or p > 16:  # a tampered row must not become a memory bomb
            raise ValueError
        salt_b, want = base64.b64decode(salt), base64.b64decode(digest)
    except (ValueError, TypeError):
        hash_secret_dummy(secret)
        return False
    got = hashlib.scrypt(secret.encode("utf-8"), salt=salt_b, n=n, r=r, p=p, maxmem=MAXMEM, dklen=len(want))
    return hmac.compare_digest(got, want)


_DUMMY_SALT = b"gawah-dummy-salt"


def hash_secret_dummy(secret: str) -> None:
    hashlib.scrypt(secret.encode("utf-8"), salt=_DUMMY_SALT, n=N, r=R, p=P, maxmem=MAXMEM, dklen=32)


def password_problem(password: str) -> str | None:
    if not isinstance(password, str) or not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        return f"Password must be {MIN_PASSWORD} to {MAX_PASSWORD} characters"
    if password.strip() != password or len(set(password)) < 3:
        return "Password is too simple"
    return None


def pin_problem(pin: str) -> str | None:
    if not isinstance(pin, str) or not PIN_RE.match(pin):
        return "PIN must be exactly 4 digits"
    digits = [int(c) for c in pin]
    if len(set(digits)) == 1 or all(b - a == 1 for a, b in zip(digits, digits[1:])) \
            or all(a - b == 1 for a, b in zip(digits, digits[1:])):
        return "PIN is too easy to guess (like 0000 or 1234)"
    return None
