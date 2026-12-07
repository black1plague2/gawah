// The outbox: every record the worker saves goes into a queue on the phone first, then is sent.
// If the send fails (no signal, server asleep) the record stays in the queue and is retried with a
// growing wait. Each record carries one Idempotency-Key (a UUID made on the phone when the record
// is made) and every retry reuses it, so the server can tell a retry from a new record.
//
// No dependencies and no top-level browser globals, so `node --test` can run it. The browser parts
// (IndexedDB, fetch, window events) are passed in; defaults are in the helpers at the bottom.

export const BACKOFF_BASE_MS = 2000;
export const BACKOFF_CAP_MS = 5 * 60 * 1000;
export const SEND_TIMEOUT_MS = 15000;

// 2 s, 4 s, 8 s ... capped at 5 minutes, with up to 20% jitter either way so many phones coming
// back online together do not all retry in the same second.
export function backoffMs(attempts, random = Math.random) {
  const n = Math.max(1, attempts);
  const raw = Math.min(BACKOFF_CAP_MS, BACKOFF_BASE_MS * 2 ** (n - 1));
  return Math.min(BACKOFF_CAP_MS, Math.round(raw * (0.8 + 0.4 * random())));
}

// Statuses worth retrying with the same key; any other non-2xx answer means the server read the
// record and said no, so retrying would only say no again.
export const retryable = (status) => status === 408 || status === 425 || status === 429 || status >= 500;

const byAge = (a, b) => (a.createdAt - b.createdAt) || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0);

// ---------- stores: { put(entry), all(), delete(key) }, all async ----------
export function memoryStore(shared = new Map()) {
  return {
    durable: false,
    map: shared,
    async put(entry) { shared.set(entry.key, structuredClone(entry)); },
    async all() { return [...shared.values()].map((e) => structuredClone(e)); },
    async delete(key) { shared.delete(key); },
  };
}

// IndexedDB survives reloads, closed tabs and a phone restart (unless the user clears site data).
export function idbStore({ name = "gawah-outbox", indexedDB = globalThis.indexedDB } = {}) {
  let opened;
  const open = () => opened ??= new Promise((resolve, reject) => {
    const req = indexedDB.open(name, 1);
    req.onupgradeneeded = () => req.result.createObjectStore("entries", { keyPath: "key" });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  const run = async (mode, work) => {
    const db = await open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction("entries", mode);
      const result = work(tx.objectStore("entries"));
      tx.oncomplete = () => resolve(result.result);
      tx.onerror = tx.onabort = () => reject(tx.error);
    });
  };
  return {
    durable: true,
    put: (entry) => run("readwrite", (s) => s.put(entry)),
    all: () => run("readonly", (s) => s.getAll()),
    delete: (key) => run("readwrite", (s) => s.delete(key)),
  };
}

// The IndexedDB store when the browser has one that works, else a memory store marked not durable.
export async function openStore(options = {}) {
  try {
    const store = idbStore(options);
    await store.all();
    return store;
  } catch {
    return memoryStore();
  }
}

// ---------- the outbox ----------
// send(entry) resolves { status, body?, retryAfterMs? } once the server answered, and throws or
// rejects when no answer came (offline, timeout). It must send entry.key as the Idempotency-Key.
export function createOutbox({
  store, send,
  now = () => Date.now(), random = Math.random,
  setTimer = (fn, ms) => setTimeout(fn, ms), clearTimer = (t) => clearTimeout(t),
  uuid = () => globalThis.crypto.randomUUID(),
  isOnline = () => true,
  lock = (fn) => fn(), // the browser passes navigator.locks so two tabs never flush together
  onChange = () => {}, onSent = () => {},
}) {
  let flushing = null, rerun = false, timer = null;

  const changed = async () => { try { onChange(await list()); } catch { /* a broken listener must not stop sending */ } };

  async function list() { return (await store.all()).sort(byAge); }

  // Save first, send second: once this resolves the record is on the phone.
  async function add(payload, { endpoint = "/api/rows", meta = {} } = {}) {
    const entry = {
      key: uuid(), endpoint, payload, meta, queuedOffline: !isOnline(),
      createdAt: now(), attempts: 0, nextAttemptAt: 0, state: "pending", lastError: null, lastStatus: null,
    };
    await store.put(entry);
    await changed();
    return entry;
  }

  // Save, then try to send for up to waitMs. { entry, sent } where sent is false when the answer has
  // not come yet (the record is safe in the queue and the send carries on in the background).
  async function submit(payload, { endpoint, meta, waitMs = 6000 } = {}) {
    const entry = await add(payload, { endpoint, meta });
    const pass = flush();
    const gone = async () => !(await store.all()).some((e) => e.key === entry.key);
    let timeout;
    const patience = new Promise((resolve) => { timeout = setTimer(resolve, waitMs); });
    await Promise.race([pass, patience]);
    clearTimer(timeout);
    return { entry, sent: await gone() };
  }

  async function attempt(entry) {
    let reply;
    try {
      reply = await send(entry);
    } catch (err) {
      return { network: true, error: err };
    }
    return { network: false, reply };
  }

  async function pass(force) {
    let stopped = false;
    for (const entry of await list()) {
      if (stopped) break;
      if (entry.state !== "pending") continue;
      if (!force && entry.nextAttemptAt > now()) continue;
      if (!isOnline()) break; // no point asking; the online event brings us back
      const result = await attempt(entry);
      const t = now();
      if (!result.network && result.reply.status >= 200 && result.reply.status < 300) {
        await store.delete(entry.key);
        await changed();
        try { onSent(entry, result.reply.body); } catch { /* ignore */ }
        continue;
      }
      entry.attempts += 1;
      if (result.network) {
        entry.lastError = "no_connection";
        entry.lastStatus = null;
        entry.nextAttemptAt = t + backoffMs(entry.attempts, random);
        stopped = true; // the network is down: do not ask for the rest right now
      } else if (retryable(result.reply.status)) {
        entry.lastStatus = result.reply.status;
        entry.lastError = result.reply.body?.message ?? `HTTP ${result.reply.status}`;
        entry.nextAttemptAt = t + Math.max(backoffMs(entry.attempts, random), result.reply.retryAfterMs ?? 0);
      } else {
        entry.state = "failed"; // the server refused it: keep it, show it, do not retry by itself
        entry.lastStatus = result.reply.status;
        entry.lastError = result.reply.body?.message ?? `HTTP ${result.reply.status}`;
      }
      if (!(await store.all()).some((e) => e.key === entry.key)) continue; // discarded while it was being sent
      await store.put(entry);
      await changed();
    }
  }

  function arm(entries) {
    clearTimer(timer);
    timer = null;
    const due = entries.filter((e) => e.state === "pending").map((e) => e.nextAttemptAt);
    if (!due.length || !isOnline()) return;
    const wait = Math.max(0, Math.min(...due) - now());
    timer = setTimer(() => { timer = null; flush(); }, wait);
  }

  // One pass at a time. A call that arrives during a pass asks for one more pass afterwards.
  // force: ignore the waiting time (used when the phone says it is back online).
  function flush({ force = false } = {}) {
    if (flushing) {
      rerun = true;
      return flushing;
    }
    flushing = lock(async () => {
      let again = true;
      while (again) {
        rerun = false;
        await pass(force);
        again = rerun;
        force = false;
      }
    }).finally(async () => {
      flushing = null;
      arm(await list());
    });
    return flushing;
  }

  // The worker taps "try again" on a refused or waiting record.
  async function retryNow(key) {
    const entry = (await store.all()).find((e) => e.key === key);
    if (!entry) return;
    Object.assign(entry, { state: "pending", attempts: 0, nextAttemptAt: 0, lastError: null, lastStatus: null });
    await store.put(entry);
    await changed();
    await flush({ force: true });
  }

  async function discard(key) {
    await store.delete(key);
    await changed();
  }

  const stop = () => { clearTimer(timer); timer = null; };

  return { add, submit, flush, list, retryNow, discard, stop, store };
}

// ---------- browser pieces ----------
export function fetchSender({ fetch = globalThis.fetch.bind(globalThis), timeoutMs = SEND_TIMEOUT_MS } = {}) {
  return async (entry) => {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), timeoutMs);
    try {
      const payload = entry.endpoint === "/api/entries" && (entry.attempts > 0 || entry.queuedOffline)
        ? { ...entry.payload, source: "offline", client_created_at: new Date(entry.createdAt).toISOString().replace(/\.\d{3}Z$/, "Z") }
        : entry.payload;
      const r = await fetch(entry.endpoint, {
        method: "POST", signal: ctl.signal,
        headers: { "content-type": "application/json", "Idempotency-Key": entry.key },
        body: JSON.stringify(payload),
      });
      const body = await r.json().catch(() => ({}));
      const seconds = Number(r.headers.get("retry-after"));
      return { status: r.status, body, retryAfterMs: Number.isFinite(seconds) && seconds > 0 ? seconds * 1000 : 0 };
    } finally {
      clearTimeout(timer);
    }
  };
}

// Retry the moment the phone says it is online or the page comes back to the front.
export function watchConnection(outbox, win = globalThis) {
  const go = () => outbox.flush({ force: true });
  win.addEventListener("online", go);
  const visible = () => { if (win.document?.visibilityState === "visible") go(); };
  win.document?.addEventListener("visibilitychange", visible);
  return () => {
    win.removeEventListener("online", go);
    win.document?.removeEventListener("visibilitychange", visible);
  };
}

export const webLock = () => (globalThis.navigator?.locks
  ? (fn) => navigator.locks.request("gawah-outbox-flush", fn)
  : (fn) => fn());
