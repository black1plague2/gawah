# Accounts: factories, people and sign-in

Everything in `server/auth/` plus `server/store/accounts.py` and the pages in `web/accounts/`.
`server/main.py` calls `auth.install(app)` once (middleware, error shape, routes, `/accounts` static files).
Nothing here edits `server/tenancy.py`: the middleware sets `request.state.factory_id`, which A's
`current_factory_id(request)` reads.

## What the middleware sets

On every HTTP and WebSocket request, `request.state` gets:

| field | meaning |
|---|---|
| `factory_id` | the caller's factory. `"default"` is the demo factory (`factories.demo = 1`) |
| `user_id` | the signed-in person, else `None` |
| `role` | `owner`, `supervisor`, `worker`, `device`, `demo` or `anonymous` (see below) |
| `user_name`, `device_id`, `csrf`, `demo_scope` | extras |

Roles:

- `owner`, `supervisor`, `worker`: a valid session cookie. The role comes from the database on every request,
  so deactivating a person or changing a PIN ends their session at once (`session_version`).
- `device`: a shared phone a supervisor or owner set up ("make this phone a station"). It may list the factory's
  worker names and sign a worker in with a PIN. Nothing else.
- `demo`: nobody signed in while `GAWAH_AUTH_REQUIRED` is off, or a demo-scoped request (below). It acts as the demo
  factory and **passes every `require_role`** so the hackathon flows and tests keep working.
- `anonymous`: nobody signed in while `GAWAH_AUTH_REQUIRED=1` and not demo-scoped. `require_role` answers 401.

A request is demo-scoped when its path is `/demo`, `/demo/...` or `/api/demo/...`, or it carries the header
`X-Gawah-Demo: 1`. A demo-scoped request is always the demo factory, even for a signed-in owner, so real data never
appears in `/demo`. The embedded screens in `/demo` (`/operator?embed=1`, `/dashboard?embed=1`) must send that header:
include `/shared/auth.js` (it adds the header when the URL has `embed=1`, and also adds the CSRF token to every
same-origin POST/PUT/PATCH/DELETE).

## Flags and environment

| variable | default | effect |
|---|---|---|
| `GAWAH_AUTH_REQUIRED` | off | on: anonymous callers get `anonymous` and `require_role` answers 401 |
| `GAWAH_SESSION_SECRET` | random per process | HMAC key for cookies. Set 32+ random characters before a pilot. Without it everyone is signed out on restart and two instances do not share sessions (a warning is logged) |
| `GAWAH_DEMO_PUBLIC` | `1` | with auth required, may anonymous demo-scoped requests use the demo factory? Set `0` on the pilot service |
| `GAWAH_SIGNUP_OPEN` | `1` | `0` closes owner sign-up (set it once the pilot factory exists) |
| `GAWAH_COOKIE_SECURE` | auto | auto = `Secure` when `X-Forwarded-Proto: https` (Cloud Run) |

## Using `require_role`

```python
from fastapi import Depends
from server.auth import require_role

@router.post("/api/rows")
def add_row(..., role=Depends(require_role("worker", "supervisor", "owner"))): ...
```

Roles are exact (an owner is not implicitly a supervisor), so list every role. On unsafe methods (`POST`, `PUT`, ...)
it also checks CSRF: the `X-CSRF-Token` header must equal the token from `GET /api/auth/me`, and a present `Origin`
must be this site. Pass `csrf=False` to skip that (only for routes the demo scripts call without a browser, none
today). The demo caller is never asked for a CSRF token (it has no login to forge).
Errors use the app's shape: 401 `{"error":"auth_required"}`, 403 `{"error":"forbidden"}` or `{"error":"csrf"}`.

WebSockets: the middleware sets `request.state` on them too (use `websocket.state.role`). Browsers send cookies on
WebSocket upgrades from any site, so `ws_live` should also check `Origin` against `Host` once auth is required.

## Route-to-role table for the merge (Opus wires these; none are wired yet)

Today's routes (from `server/api/`):

| route | roles |
|---|---|
| `POST /api/rows`, `POST /api/downtime`, `POST /api/witness`, `POST /api/parse`, `POST /api/confirm`, `POST /api/events` | worker, supervisor, owner |
| `WS /ws/live` (the voice session) | worker, supervisor, owner |
| `GET /api/rows`, `/api/rows.csv`, `/api/rows.json`, `/api/downtime`, `/api/stats`, `/api/pareto`, `/api/seal/verify`, `/api/reviews`, `/photos/{file}` | worker, supervisor, owner (read) |
| `POST /api/rows/{id}/review` (resolve a dial or voice disagreement) | supervisor, owner |
| `GET /api/savings`, `POST /api/analyst`, `POST /api/analyst/handover` | supervisor, owner |
| `POST /api/demo/seed` | owner (the demo caller passes anyway) |
| `GET /api/health`, `GET /api/config`, `GET /api/auth/me` | open |

New routes from the other workstreams:

| route | roles |
|---|---|
| `POST /api/entries`, `GET /api/stations/{id}` | worker, supervisor, owner |
| `GET /api/entries` | worker (own station), supervisor, owner |
| `GET/POST /api/registers` | read: all three; write: owner |
| `GET /api/usage`, accuracy settings and consent switch | owner |
| accuracy dashboard, learned-phrase approvals | supervisor, owner |
| Excel/PDF export | supervisor, owner |

Pages (`/operator`, `/dashboard`, `/audit`) stay public HTML; the data calls they make are what get protected.
Worker screens redirect to `/worker` on a 401; owner screens to `/signin`.

## Routes added by this workstream

| route | who |
|---|---|
| `GET /api/auth/me` | anyone. Returns role, user, factory (`demo` flag) and the CSRF token |
| `POST /api/auth/signup` | anyone (owner sign-up, makes a factory and its owner) |
| `POST /api/auth/login`, `POST /api/auth/logout` | anyone (owner and supervisor email + password) |
| `POST /api/auth/device` | owner, supervisor (turns this phone into a station and signs that person out of it) |
| `GET /api/auth/workers`, `POST /api/auth/worker-login` | station phone, or any signed-in person of the factory |
| `GET /api/users`, `POST /api/users` | owner, supervisor (a supervisor can only add workers) |
| `POST /api/users/{id}/active`, `/pin`, `/unlock` | owner (supervisors and workers), supervisor (workers) |
| `GET /api/devices`, `POST /api/devices/{id}/revoke` | owner, supervisor |
| pages `/signup`, `/signin`, `/team`, `/worker` | public HTML |

## Security notes

- Passwords and PINs: scrypt (N=2^15, r=8, p=1, 16-byte salt), parameters stored in the hash, constant-time compare.
- PIN: exactly 4 digits, trivial ones (0000, 1234, 4321) refused. 4 digits is only 10,000 values, so the real
  protection is the limit: 5 wrong tries lock that worker for 15 minutes (or until a supervisor unlocks), a phone
  gets 20 wrong tries per 10 minutes across all names, an IP 60. Locked workers cannot sign in even with the right PIN.
- Password sign-in: 5 wrong tries per typed email (real or not) lock it for 15 minutes; 30 per IP. The error text and
  timing are identical for unknown email, wrong password and switched-off account. Cost: someone can lock an owner out
  for 15 minutes by typing wrong passwords. Sign-up does reveal that an email is taken (409), which is the usual
  trade-off without email verification.
- Cookies: `HttpOnly`, `SameSite=Lax`, `Secure` behind HTTPS, HMAC-SHA256 signed with the cookie kind inside the MAC
  (a device cookie is not a session cookie), expiry inside the signed payload. Owner/supervisor sessions last 7 days,
  worker sessions 12 hours (one shift), station phones 30 days (revocable).
- CSRF: per-session token (signed csrf cookie before sign-in) in `X-CSRF-Token`, plus an `Origin` check.
- Cross-factory: the factory always comes from the signed cookie and the database row, never from the request body.
  Another factory's person, phone or id answers 404 (or the same "wrong PIN" as an unknown name).
- The tables live in `bolo.db` (SQLite) or the `DATABASE_URL` Postgres: `factories`, `users`, `devices`, `throttle`.
  The Postgres path is written but only the SQLite path is exercised by the tests.
