"""Small in-process abuse limits for the unauthenticated demo (one Cloud Run instance)."""
import time
from collections import defaultdict, deque
from threading import Lock

_lock = Lock()


def client_ip(request) -> str:
    # Cloud Run appends the caller's real address as the LAST hop; earlier hops are whatever the caller sent.
    forwarded = request.headers.get("x-forwarded-for", "")
    last = forwarded.split(",")[-1].strip()
    return last or (request.client.host if request.client else "unknown")


class VisionGate:
    """At most one running vision call per IP, MAX_GLOBAL at once, and PER_MINUTE started per minute."""
    MAX_GLOBAL = 4
    PER_MINUTE = 20

    def __init__(self):
        self.active = set()
        self.running = 0
        self.starts = deque()

    def acquire(self, ip: str) -> bool:
        now = time.monotonic()
        with _lock:
            while self.starts and now - self.starts[0] > 60:
                self.starts.popleft()
            if ip in self.active or self.running >= self.MAX_GLOBAL or len(self.starts) >= self.PER_MINUTE:
                return False
            self.active.add(ip)
            self.running += 1
            self.starts.append(now)
            return True

    def release(self, ip: str) -> None:
        with _lock:
            if ip in self.active:
                self.active.discard(ip)
                self.running -= 1


vision = VisionGate()


class WriteLimiter:
    """Per-IP sliding window for anonymous writes. Loopback (ops seeding, tests) is exempt."""
    PER_MINUTE = 30
    EXEMPT = {"127.0.0.1", "::1", "localhost", "testclient"}

    def __init__(self):
        self.hits = defaultdict(deque)

    def allow(self, ip: str) -> bool:
        if ip in self.EXEMPT:
            return True
        now = time.monotonic()
        with _lock:
            hits = self.hits[ip]
            while hits and now - hits[0] > 60:
                hits.popleft()
            if len(hits) >= self.PER_MINUTE:
                return False
            hits.append(now)
            if len(self.hits) > 5000:  # Forget idle IPs so the table itself stays small.
                for key in [k for k, v in self.hits.items() if not v or now - v[-1] > 60]:
                    del self.hits[key]
            return True


writes = WriteLimiter()


def write_refusal(request):
    """None if this anonymous write may proceed, else a 429 JSON response in the routes' error shape."""
    from fastapi.responses import JSONResponse
    if writes.allow(client_ip(request)):
        return None
    return JSONResponse(status_code=429, content={"error": "busy", "message": "Too many saves; wait a minute and try again"})
