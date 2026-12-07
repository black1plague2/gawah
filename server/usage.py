"""AI usage meter: one row per Gemini call (Live session, dial photo, analyst turn).

Kept in its own small SQLite file (usage.db, next to the main database), so it works the same whether the main store is
SQLite or Postgres and never touches the register schema. The backup job copies it with the main database.

What a row holds: when, factory, kind (live / witness / analyst / draft), model, input tokens, output tokens, audio seconds,
latency, ok or failed, and for a failure a short reason (the exception class and code, never its message, which can echo
a prompt). Prices are an ESTIMATE from server/config.py, labelled as such everywhere they are shown.

The meter never raises into the caller: a broken meter must not break a worker's save.
"""
import logging
import sqlite3
import time
from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import timedelta

from . import config, obs

log = logging.getLogger("gawah.usage")

SCHEMA = """CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    factory_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    audio_seconds REAL NOT NULL DEFAULT 0,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    ok INTEGER NOT NULL,
    reason TEXT
)"""
INDEX = "CREATE INDEX IF NOT EXISTS usage_factory_time ON usage (factory_id, created_at)"
KINDS = ("live", "witness", "analyst", "draft")

# The scope state of the request being served (set by obs.RequestContextMiddleware). Reading the factory from it at
# record time means it works whenever the accounts middleware sets request.state.factory_id, before or after ours.
_state_var: ContextVar = ContextVar("gawah_request_state", default=None)
_current_call: ContextVar = ContextVar("gawah_live_call", default=None)


def bind(state: dict):
    return _state_var.set(state)


def unbind(token) -> None:
    _state_var.reset(token)


def current_factory_id() -> str:
    state = _state_var.get()
    return (state.get("factory_id") if state else None) or "default"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.data_dir() / "usage.db", timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(SCHEMA)
    conn.execute(INDEX)
    return conn


def _now_iso() -> str:
    from .store import db
    return db.iso(db.now())


def record(kind: str, model: str, *, input_tokens: int = 0, output_tokens: int = 0, audio_seconds: float = 0.0,
           latency_ms: int = 0, ok: bool = True, reason: str | None = None, factory_id: str | None = None) -> None:
    """Store one call. A failed call is also logged with its reason. Never raises."""
    factory_id = factory_id or current_factory_id()
    if not ok:
        obs.log_event(log, logging.WARNING, "ai_call_failed", kind=kind, model=model, reason=reason or "unknown",
                      latency_ms=latency_ms, factory_id=factory_id)
    try:
        with closing(_connect()) as conn:
            conn.execute("INSERT INTO usage (created_at, factory_id, kind, model, input_tokens, output_tokens, "
                         "audio_seconds, latency_ms, ok, reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (_now_iso(), factory_id, kind, model, max(0, int(input_tokens)), max(0, int(output_tokens)),
                          max(0.0, float(audio_seconds)), max(0, int(latency_ms)), 1 if ok else 0,
                          (reason or None) if not ok else None))
    except Exception as error:  # the meter must never take a save down with it
        obs.log_event(log, logging.ERROR, "usage_record_failed", error=type(error).__name__)


def failure_reason(error: BaseException) -> str:
    """Exception class plus HTTP-style code when there is one. Never the message: it can carry request details."""
    code = getattr(error, "code", None) or getattr(error, "status_code", None)
    name = type(error).__name__
    return f"{name}:{code}" if isinstance(code, (int, str)) and code else name


class Call:
    """Accumulates tokens from the model's responses or events for one metered call."""

    def __init__(self, kind: str, model: str, factory_id: str | None = None):
        self.kind, self.model = kind, model
        self.factory_id = factory_id
        self.input_tokens = self.output_tokens = 0
        self.audio_seconds = 0.0
        self.reason: str | None = None
        self._started = time.perf_counter()
        self._done = False

    def observe(self, response) -> None:
        """Add the usage_metadata of a response or event, when it has one. Thinking tokens bill as output."""
        meta = getattr(response, "usage_metadata", None)
        if meta is None:
            return
        self.input_tokens += _count(meta, "prompt_token_count")
        self.output_tokens += _count(meta, "candidates_token_count") + _count(meta, "thoughts_token_count")

    def note(self, reason: str) -> None:
        """Say why the call is failing, for the case where the code raises its own generic error."""
        self.reason = reason

    def finish(self, ok: bool = True, reason: str | None = None) -> None:
        if self._done:
            return
        self._done = True
        elapsed = time.perf_counter() - self._started
        if self.kind == "live":
            self.audio_seconds = elapsed  # a Live session streams audio for its whole length
        record(self.kind, self.model, input_tokens=self.input_tokens, output_tokens=self.output_tokens,
               audio_seconds=self.audio_seconds, latency_ms=round(elapsed * 1000), ok=ok,
               reason=reason or self.reason, factory_id=self.factory_id)


def _count(meta, name: str) -> int:
    value = getattr(meta, name, None)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


@contextmanager
def track(kind: str, model: str):
    """with usage.track("witness", model) as call: response = ...; call.observe(response)
    Records ok when the block ends normally and a failure (with its reason) when it raises. The error still propagates."""
    call = Call(kind, model)
    try:
        yield call
    except BaseException as error:
        call.finish(ok=False, reason=call.reason or failure_reason(error))
        raise
    call.finish(ok=True)


def start_live(model: str) -> Call:
    """Begin metering a Live session. Tasks created afterwards (the downstream reader) see it through observe()."""
    call = Call("live", model)
    _current_call.set(call)
    return call


def observe(event) -> None:
    """Feed a Live event to the session being metered. No-op when no session was started."""
    call = _current_call.get()
    if call is not None:
        call.observe(event)


def live_model_name() -> str:
    import os
    return os.environ.get("GAWAH_LIVE_MODEL", "gemini-3.8-live")


# ---- reading it back ----

def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    prices = config.usage_prices()
    price = prices.get(model) or prices["default"]
    return (input_tokens * price["input_per_m"] + output_tokens * price["output_per_m"]) / 1_000_000


def cost_inr(model: str, input_tokens: int, output_tokens: int) -> float:
    return cost_usd(model, input_tokens, output_tokens) * config.USD_TO_INR


def saved_count(factory_id: str, start: str, end: str) -> int:
    """Records actually saved in [start, end) for this factory: non-seed rows plus register entries."""
    from .store import db
    rows = db.query(
        "SELECT COUNT(*) AS n FROM rows WHERE factory_id = ? AND source != 'seed' AND created_at >= ? AND created_at < ?",
        (factory_id, start, end),
    )[0]["n"]
    entries = db.query(
        "SELECT COUNT(*) AS n FROM entries WHERE factory_id = ? AND created_at >= ? AND created_at < ?",
        (factory_id, start, end),
    )[0]["n"]
    return rows + entries


def summary(factory_id: str, first, last) -> dict:
    """Usage between the IST days first and last, one factory. Costs are estimates; cost_per_saved_record_inr is None
    (shown as "no data yet") when nothing was saved or nothing was metered."""
    from .store import events
    start, end = events.day_bounds(first, last)
    with closing(_connect()) as conn:
        found = conn.execute(
            "SELECT kind, model, COUNT(*) AS calls, SUM(1 - ok) AS failed, SUM(input_tokens) AS input_tokens, "
            "SUM(output_tokens) AS output_tokens, SUM(audio_seconds) AS audio_seconds, AVG(latency_ms) AS avg_latency_ms "
            "FROM usage WHERE factory_id = ? AND created_at >= ? AND created_at < ? GROUP BY kind, model "
            "ORDER BY kind, model", (factory_id, start, end)).fetchall()
    lines, total = [], 0.0
    for r in found:
        cost = cost_inr(r["model"], r["input_tokens"], r["output_tokens"])
        total += cost
        lines.append({"kind": r["kind"], "model": r["model"], "calls": r["calls"], "failed": r["failed"] or 0,
                      "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"],
                      "audio_seconds": round(r["audio_seconds"], 1), "avg_latency_ms": round(r["avg_latency_ms"]),
                      "estimated_cost_inr": round(cost, 4)})
    saved = saved_count(factory_id, start, end)
    return {"from": first.isoformat(), "to": last.isoformat(), "factory_id": factory_id,
            "calls": sum(l["calls"] for l in lines), "failed_calls": sum(l["failed"] for l in lines),
            "by_model": lines, "estimated_cost_inr": round(total, 4), "saved_records": saved,
            "cost_per_saved_record_inr": round(total / saved, 4) if saved and lines else None,
            "price_note": config.PRICE_NOTE, "usd_to_inr": config.USD_TO_INR}


def default_span():
    """The last 7 IST days including today."""
    from .store import events
    last = events.today()
    return last - timedelta(days=6), last
