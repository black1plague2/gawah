"""Account routes: sign-up, sign-in, workers and supervisors, shared-phone devices, and the four pages."""
import re

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict

from .. import config
from ..api.limits import client_ip
from ..store import accounts
from . import passwords, settings, tokens
from .deps import check_csrf, require_role

router = APIRouter()
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")

# Attempt limits: (failures, window seconds, lock seconds)
PIN_LIMIT = (5, 15 * 60, 15 * 60)       # per worker: 5 wrong PINs lock that worker for 15 minutes
DEVICE_LIMIT = (20, 10 * 60, 10 * 60)   # per shared phone, across all workers
LOGIN_LIMIT = (5, 15 * 60, 15 * 60)     # per email address typed (real or not, so nothing is revealed)
IP_LOGIN_LIMIT = (30, 15 * 60, 15 * 60)
SIGNUP_LIMIT = (10, 60 * 60, 60 * 60)   # sign-up attempts per IP


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=300)


class SignupIn(Body):
    factory_name: str
    name: str
    email: str
    password: str


class LoginIn(Body):
    email: str
    password: str


class WorkerLoginIn(Body):
    worker_id: str
    pin: str


class UserIn(Body):
    role: str
    name: str
    email: str | None = None
    password: str | None = None
    pin: str | None = None


class ActiveIn(Body):
    active: bool


class PinIn(Body):
    pin: str


class DeviceIn(Body):
    label: str = "Shared phone"


def _fail(status: int, error: str, message: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error, "message": message, **extra})


def _public_user(user: dict, *, locked_for: int | None = None) -> dict:
    out = {"id": user["id"], "name": user["name"], "role": user["role"], "active": bool(user["active"])}
    if user.get("email"):
        out["email"] = user["email"]
    if locked_for is not None:
        out["locked_seconds"] = locked_for
    return out


def _public_factory(factory: dict | None) -> dict | None:
    return {"id": factory["id"], "name": factory["name"], "demo": bool(factory["demo"])} if factory else None


def _set_cookie(response, request: Request, name: str, value: str, max_age: int) -> None:
    response.set_cookie(name, value, max_age=max_age, httponly=True, samesite="lax",
                        secure=settings.cookie_secure(request.headers), path="/")


def _session_json(request: Request, user: dict, content: dict, status: int = 200) -> JSONResponse:
    """A JSON reply that also signs the person in: new session cookie, fresh CSRF token (returned in the body)."""
    csrf = tokens.new_nonce()
    ttl = settings.WORKER_SESSION_SECONDS if user["role"] == "worker" else settings.OWNER_SESSION_SECONDS
    value = tokens.sign("session", {"uid": user["id"], "fid": user["factory_id"], "sv": user["session_version"],
                                    "csrf": csrf}, ttl)
    response = JSONResponse(status_code=status, content={**content, "csrf": csrf})
    _set_cookie(response, request, settings.SESSION_COOKIE, value, ttl)
    return response


def _csrf_guard(request: Request) -> None:
    check_csrf(request)


def _blocked(key: str) -> int:
    return accounts.locked_for(key)


def _count(key: str, limit: tuple[int, int, int]) -> int:
    return accounts.record_failure(key, limit=limit[0], window=limit[1], lock=limit[2])


_BAD_LOGIN = ("bad_login", "Email or password is wrong")
_TOO_MANY = ("too_many_attempts", "Too many tries. Wait a little and try again")


# ---- who am I --------------------------------------------------------------------------------------------------

@router.get("/api/auth/me")
def me(request: Request):
    """Always safe to call. Returns the CSRF token this browser must send on every state-changing request."""
    state = request.state
    csrf, new_cookie = state.csrf, None
    if not csrf:  # an anonymous browser gets a signed csrf cookie of its own
        csrf = tokens.new_nonce()
        new_cookie = tokens.sign("csrf", {"n": csrf}, settings.CSRF_SECONDS)
    user = accounts.get_user(state.user_id) if state.user_id else None
    response = JSONResponse({"authenticated": state.role in ("owner", "supervisor", "worker"),
                             "role": state.role, "auth_required": settings.auth_required(), "csrf": csrf,
                             "user": _public_user(user) if user else None,
                             "factory": _public_factory(accounts.get_factory(state.factory_id))})
    if new_cookie:
        _set_cookie(response, request, settings.CSRF_COOKIE, new_cookie, settings.CSRF_SECONDS)
    response.headers["cache-control"] = "no-store"
    return response


# ---- owner sign-up, sign-in, sign-out --------------------------------------------------------------------------

@router.post("/api/auth/signup", status_code=201)
def signup(data: SignupIn, request: Request, _=Depends(_csrf_guard)):
    if not settings.signup_open():
        return _fail(403, "signup_closed", "New factories cannot sign up here")
    ip = "ip:signup:" + client_ip(request)
    if _blocked(ip):
        return _fail(429, *_TOO_MANY)
    _count(ip, SIGNUP_LIMIT)
    factory_name, name, email = data.factory_name.strip(), data.name.strip(), data.email.strip().lower()
    if not 1 <= len(factory_name) <= 80 or not 1 <= len(name) <= 60:
        return _fail(422, "invalid", "Factory name and your name are required")
    if len(email) > 254 or not EMAIL_RE.match(email):
        return _fail(422, "invalid_email", "Enter a valid email")
    if problem := passwords.password_problem(data.password):
        return _fail(422, "weak_password", problem)
    try:
        factory, user = accounts.create_factory_with_owner(factory_name, name, email,
                                                           passwords.hash_secret(data.password))
    except accounts.EmailTaken:
        return _fail(409, "email_taken", "This email already has an account. Sign in instead")
    return _session_json(request, user, {"user": _public_user(user), "factory": _public_factory(factory)}, 201)


@router.post("/api/auth/login")
def login(data: LoginIn, request: Request, _=Depends(_csrf_guard)):
    email = data.email.strip().lower()[:254]
    keys = ("email:" + email, "ip:login:" + client_ip(request))
    if any(_blocked(k) for k in keys):
        return _fail(429, *_TOO_MANY)
    user = accounts.get_user_by_email(email)
    # verify_secret runs scrypt even for an unknown account, so timing and wording give nothing away.
    good = passwords.verify_secret(data.password, user["password_hash"] if user else None)
    if not (user and good and user["active"] and user["role"] in ("owner", "supervisor")):
        _count(keys[0], LOGIN_LIMIT)
        _count(keys[1], IP_LOGIN_LIMIT)
        return _fail(401, *_BAD_LOGIN)
    accounts.clear(keys[0])
    return _session_json(request, user, {"user": _public_user(user),
                                         "factory": _public_factory(accounts.get_factory(user["factory_id"]))})


@router.post("/api/auth/logout")
def logout(request: Request, _=Depends(_csrf_guard)):
    """Ends the person's session. A shared phone keeps its device cookie, so the worker picker comes back."""
    response = JSONResponse({"ok": True})
    response.delete_cookie(settings.SESSION_COOKIE, path="/")
    return response


# ---- shared phone: device cookie, worker picker, PIN sign-in ---------------------------------------------------

@router.post("/api/auth/device", status_code=201)
def make_device(data: DeviceIn, request: Request, role=Depends(require_role("owner", "supervisor"))):
    """A supervisor or owner marks this phone as a station phone. It can then list the factory's workers."""
    if role == "demo":
        return _fail(403, "forbidden", "Sign in as the owner or a supervisor first")
    label = data.label.strip()[:60] or "Shared phone"
    device = accounts.create_device(request.state.factory_id, label, request.state.user_id)
    csrf = tokens.new_nonce()
    # The owner or supervisor is signed out of this phone (the device cookie stays), so a worker's entries are never
    # recorded as the owner's.
    response = JSONResponse(status_code=201, content={"device": {"id": device["id"], "label": device["label"]},
                                                      "signed_out": True})
    response.delete_cookie(settings.SESSION_COOKIE, path="/")
    _set_cookie(response, request, settings.DEVICE_COOKIE,
                tokens.sign("device", {"did": device["id"], "fid": device["factory_id"], "csrf": csrf},
                            settings.DEVICE_SECONDS), settings.DEVICE_SECONDS)
    return response


@router.get("/api/auth/workers")
def workers(request: Request, role=Depends(require_role("device", "owner", "supervisor", "worker", csrf=False))):
    """Names only, for the picker. Needs a station phone or a signed-in person of the same factory."""
    if role == "demo":
        return {"workers": []}
    people = accounts.list_users(request.state.factory_id)
    return {"workers": [{"id": u["id"], "name": u["name"]} for u in people if u["role"] == "worker" and u["active"]]}


@router.post("/api/auth/worker-login")
def worker_login(data: WorkerLoginIn, request: Request,
                 role=Depends(require_role("device", "owner", "supervisor", "worker"))):
    if role == "demo":
        return _fail(401, "bad_pin", "Name or PIN is wrong")
    factory_id = request.state.factory_id
    # Attempts are counted per phone (or per signed-in person) and per IP, so guessing across names stops too.
    holder = "dev:" + (request.state.device_id or request.state.user_id or "?")
    ipkey = "ip:pin:" + client_ip(request)
    if _blocked(holder) or _blocked(ipkey):
        return _fail(429, *_TOO_MANY)
    worker = accounts.get_user(data.worker_id[:64])
    pin_key = "pin:" + data.worker_id[:64]
    valid = bool(worker and worker["factory_id"] == factory_id and worker["role"] == "worker" and worker["active"])
    if valid and (wait := _blocked(pin_key)):
        return _fail(423, "locked", "Too many wrong PINs. Ask a supervisor to unlock, or wait", retry_after=wait)
    good = passwords.verify_secret(data.pin, worker["pin_hash"] if valid else None)
    if not (valid and good):
        _count(holder, DEVICE_LIMIT)
        _count(ipkey, (60, 10 * 60, 10 * 60))
        if valid:
            left = _count(pin_key, PIN_LIMIT)
            if left == 0:
                return _fail(423, "locked", "Too many wrong PINs. Ask a supervisor to unlock, or wait",
                             retry_after=PIN_LIMIT[2])
            return _fail(401, "bad_pin", "Name or PIN is wrong", attempts_left=left)
        return _fail(401, "bad_pin", "Name or PIN is wrong")
    accounts.clear(pin_key)
    return _session_json(request, worker, {"user": _public_user(worker),
                                           "factory": _public_factory(accounts.get_factory(worker["factory_id"]))})


@router.get("/api/devices")
def devices(request: Request, role=Depends(require_role("owner", "supervisor"))):
    if role == "demo":
        return {"devices": []}
    return {"devices": [{"id": d["id"], "label": d["label"], "revoked": bool(d["revoked"])}
                        for d in accounts.list_devices(request.state.factory_id)]}


@router.post("/api/devices/{device_id}/revoke")
def revoke_device(device_id: str, request: Request, role=Depends(require_role("owner", "supervisor"))):
    if role == "demo" or not accounts.revoke_device(request.state.factory_id, device_id):
        return _fail(404, "not_found", "No such device")
    return {"ok": True}


# ---- people ----------------------------------------------------------------------------------------------------

def _own_factory_target(request: Request, user_id: str) -> dict | None:
    """The person to change, only if they belong to the caller's factory (others look like "not found"), and only
    people the caller may manage: the owner manages supervisors and workers, a supervisor manages workers."""
    target = accounts.get_user(user_id[:64])
    if not target or target["factory_id"] != request.state.factory_id or target["role"] == "owner":
        return None
    if request.state.role == "supervisor" and target["role"] != "worker":
        return None
    return target


@router.get("/api/users")
def list_people(request: Request, role=Depends(require_role("owner", "supervisor"))):
    if role == "demo":
        return {"users": []}
    out = []
    for u in accounts.list_users(request.state.factory_id):
        locked = accounts.locked_for("pin:" + u["id"]) if u["role"] == "worker" else None
        out.append(_public_user(u, locked_for=locked or None))
    return {"users": out}


@router.post("/api/users", status_code=201)
def add_person(data: UserIn, request: Request, role=Depends(require_role("owner", "supervisor"))):
    if role == "demo" or (accounts.get_factory(request.state.factory_id) or {}).get("demo"):
        return _fail(403, "forbidden", "People cannot be added to the demo factory")
    if data.role not in ("supervisor", "worker"):
        return _fail(422, "invalid_role", "Role must be supervisor or worker")
    if role == "supervisor" and data.role != "worker":
        return _fail(403, "forbidden", "Only the owner can add supervisors")
    name = data.name.strip()
    if not 1 <= len(name) <= 60:
        return _fail(422, "invalid", "Name is required (up to 60 characters)")
    try:
        if data.role == "worker":
            if problem := passwords.pin_problem(data.pin or ""):
                return _fail(422, "weak_pin", problem)
            user = accounts.create_user(request.state.factory_id, "worker", name,
                                        pin_hash=passwords.hash_secret(data.pin))
        else:
            email = (data.email or "").strip().lower()
            if len(email) > 254 or not EMAIL_RE.match(email):
                return _fail(422, "invalid_email", "Enter a valid email")
            if problem := passwords.password_problem(data.password or ""):
                return _fail(422, "weak_password", problem)
            user = accounts.create_user(request.state.factory_id, "supervisor", name, email=email,
                                        password_hash=passwords.hash_secret(data.password))
    except accounts.EmailTaken:
        return _fail(409, "email_taken", "This email already has an account")
    except ValueError:
        return _fail(409, "name_taken", "A worker with this name already exists. Add a surname or initial")
    return JSONResponse(status_code=201, content={"user": _public_user(user)})


@router.post("/api/users/{user_id}/active")
def set_active(user_id: str, data: ActiveIn, request: Request, role=Depends(require_role("owner", "supervisor"))):
    target = None if role == "demo" else _own_factory_target(request, user_id)
    if not target:
        return _fail(404, "not_found", "No such person")
    accounts.set_active(target["id"], data.active)
    return {"ok": True}


@router.post("/api/users/{user_id}/pin")
def reset_pin(user_id: str, data: PinIn, request: Request, role=Depends(require_role("owner", "supervisor"))):
    target = None if role == "demo" else _own_factory_target(request, user_id)
    if not target or target["role"] != "worker":
        return _fail(404, "not_found", "No such worker")
    if problem := passwords.pin_problem(data.pin):
        return _fail(422, "weak_pin", problem)
    accounts.set_pin_hash(target["id"], passwords.hash_secret(data.pin))
    accounts.clear("pin:" + target["id"])
    return {"ok": True}


@router.post("/api/users/{user_id}/unlock")
def unlock(user_id: str, request: Request, role=Depends(require_role("owner", "supervisor"))):
    target = None if role == "demo" else _own_factory_target(request, user_id)
    if not target or target["role"] != "worker":
        return _fail(404, "not_found", "No such worker")
    accounts.clear("pin:" + target["id"])
    return {"ok": True}


# ---- pages -----------------------------------------------------------------------------------------------------

def _page(name: str):
    def serve():
        return FileResponse(config.WEB_DIR / "accounts" / name, headers={"Cache-Control": "no-store"})
    return serve


for path, file in (("/signin", "signin.html"), ("/signup", "signup.html"), ("/team", "team.html"),
                   ("/worker", "worker.html")):
    router.add_api_route(path, _page(file), methods=["GET"], include_in_schema=False)
