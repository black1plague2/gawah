// Run with: node --test tests/js
import test from "node:test";
import assert from "node:assert/strict";
import { backoffMs, BACKOFF_CAP_MS, createOutbox, fetchSender, memoryStore, retryable, watchConnection } from "../../web/station/outbox.js";

// A clock and timer the test controls, and a fake server that remembers keys like the real one will.
function rig({ store = memoryStore(), online = true } = {}) {
  const clock = { t: 1_000_000, timers: [], online };
  const server = { calls: [], saved: new Map(), mode: "ok", status: 200, afterSaveFail: false };
  let n = 0;
  const send = async (entry) => {
    server.calls.push(entry.key);
    if (server.mode === "down") throw new TypeError("Failed to fetch");
    if (server.mode === "status") return { status: server.status, body: { message: `no ${server.status}` } };
    if (!server.saved.has(entry.key)) server.saved.set(entry.key, entry.payload); // dedupe by key
    if (server.afterSaveFail) throw new TypeError("response lost");
    return { status: 201, body: { id: server.saved.size } };
  };
  const outbox = createOutbox({
    store, send,
    now: () => clock.t, random: () => 0.5,
    setTimer: (fn, ms) => { const timer = { fn, at: clock.t + ms, live: true }; clock.timers.push(timer); return timer; },
    clearTimer: (timer) => { if (timer) timer.live = false; },
    uuid: () => `key-${++n}`, isOnline: () => clock.online,
  });
  const tick = async (ms) => {
    clock.t += ms;
    for (const timer of clock.timers.filter((x) => x.live && x.at <= clock.t)) { timer.live = false; timer.fn(); }
    await new Promise((r) => setImmediate(r));
    await outbox.flush(); // settle any pass that a timer started
  };
  return { outbox, clock, server, tick, store };
}

const row = (batch) => ({ station_id: "oven-line", batch_no: batch, machine: "Oven 1", temperature_c: 180, rejects: 2, source: "typed" });
const settle = () => new Promise((r) => setImmediate(r));

test("a saved record is sent once and leaves the queue", async () => {
  const { outbox, server } = rig();
  const { sent, entry } = await outbox.submit(row(12));
  assert.equal(sent, true);
  assert.deepEqual(server.calls, [entry.key]);
  assert.equal((await outbox.list()).length, 0);
});

test("when the server is down the record stays queued and keeps its key", async () => {
  const { outbox, server } = rig();
  server.mode = "down";
  const { sent, entry } = await outbox.submit(row(12));
  assert.equal(sent, false);
  const [queued] = await outbox.list();
  assert.equal(queued.key, entry.key);
  assert.equal(queued.state, "pending");
  assert.equal(queued.attempts, 1);
  assert.equal(queued.lastError, "no_connection");
  assert.deepEqual(queued.payload, row(12));
});

test("backoff doubles from 2 s and stops growing at 5 minutes", () => {
  const mid = () => 0.5; // jitter factor 1.0
  assert.deepEqual([1, 2, 3, 4].map((n) => backoffMs(n, mid)), [2000, 4000, 8000, 16000]);
  assert.equal(backoffMs(30, mid), BACKOFF_CAP_MS);
  assert.ok(backoffMs(1, () => 0) >= 1600 && backoffMs(1, () => 1) <= 2400);
  assert.ok(backoffMs(30, () => 1) <= BACKOFF_CAP_MS);
});

test("retries wait for the backoff, then send with the same key", async () => {
  const { outbox, server, tick } = rig();
  server.mode = "down";
  const { entry } = await outbox.submit(row(7));
  assert.equal(server.calls.length, 1);
  await tick(1000);                       // too early
  assert.equal(server.calls.length, 1);
  await tick(1500);                       // past the 2 s wait: second try, still down
  assert.equal(server.calls.length, 2);
  server.mode = "ok";
  await tick(3000);                       // second wait is 4 s: not yet
  assert.equal(server.calls.length, 2);
  await tick(2000);
  assert.equal(server.calls.length, 3);
  assert.deepEqual([...new Set(server.calls)], [entry.key]);   // one key on every attempt
  assert.equal(server.saved.size, 1);
  assert.equal((await outbox.list()).length, 0);
});

test("a lost answer is retried with the same key and saves once", async () => {
  const { outbox, server, tick } = rig();
  server.afterSaveFail = true;           // the server saved it but the phone never heard back
  await outbox.submit(row(3));
  assert.equal((await outbox.list()).length, 1);
  server.afterSaveFail = false;
  await tick(3000);
  assert.equal(server.calls.length, 2);
  assert.equal(server.saved.size, 1);
  assert.equal((await outbox.list()).length, 0);
});

test("overlapping flushes never send the same record twice", async () => {
  const { outbox, server } = rig();
  await outbox.add(row(1));
  await Promise.all([outbox.flush(), outbox.flush(), outbox.flush({ force: true })]);
  assert.equal(server.calls.length, 1);
});

test("a record made during a pass is picked up by the same flush call", async () => {
  const { outbox, server } = rig();
  await outbox.add(row(1));
  const first = outbox.flush();
  await outbox.add(row(2));
  await outbox.flush();
  await first;
  assert.equal(server.saved.size, 2);
  assert.equal(server.calls.length, 2);
});

test("queued records survive a reload (new outbox over the same store)", async () => {
  const shared = new Map();
  const a = rig({ store: memoryStore(shared) });
  a.server.mode = "down";
  const { entry } = await a.outbox.submit(row(9));
  a.outbox.stop();
  // the page reloads: a new outbox, the same on-disk store
  const b = rig({ store: memoryStore(shared) });
  assert.equal((await b.outbox.list()).length, 1);
  await b.outbox.flush({ force: true });
  assert.deepEqual(b.server.calls, [entry.key]);
  assert.equal((await b.outbox.list()).length, 0);
});

test("nothing is sent while the phone is offline, and the wait does not grow", async () => {
  const { outbox, server, clock } = rig({ online: false });
  const { sent } = await outbox.submit(row(4));
  assert.equal(sent, false);
  assert.equal(server.calls.length, 0);
  assert.equal((await outbox.list())[0].attempts, 0);
  clock.online = true;
  await outbox.flush({ force: true });                 // what the online event does
  assert.equal(server.calls.length, 1);
  assert.equal((await outbox.list()).length, 0);
});

test("the online event retries at once, ignoring a long wait", async () => {
  const { outbox, server } = rig();
  server.mode = "down";
  await outbox.submit(row(5));
  server.mode = "ok";
  const handlers = {};
  const win = { addEventListener: (n, f) => { handlers[n] = f; }, removeEventListener() {}, document: null };
  watchConnection(outbox, win);
  handlers.online();
  await settle(); await settle();
  assert.equal(server.saved.size, 1);
  assert.equal((await outbox.list()).length, 0);
});

test("a record the server refuses is kept as failed and not retried by itself", async () => {
  const { outbox, server, tick } = rig();
  server.mode = "status"; server.status = 422;
  await outbox.submit(row(6));
  const [entry] = await outbox.list();
  assert.equal(entry.state, "failed");
  assert.equal(entry.lastStatus, 422);
  assert.equal(entry.lastError, "no 422");
  await tick(10 * 60 * 1000);
  assert.equal(server.calls.length, 1);
  // the worker taps "try again" once the cause is fixed
  server.mode = "ok";
  await outbox.retryNow(entry.key);
  assert.equal((await outbox.list()).length, 0);
  assert.equal(server.calls.length, 2);
});

test("server errors and too-many-requests are retried; other 4xx are not", () => {
  for (const s of [408, 425, 429, 500, 502, 503]) assert.equal(retryable(s), true, String(s));
  for (const s of [400, 401, 403, 404, 409, 422]) assert.equal(retryable(s), false, String(s));
});

test("a 503 is retried later with the same key", async () => {
  const { outbox, server, tick } = rig();
  server.mode = "status"; server.status = 503;
  const { entry } = await outbox.submit(row(8));
  assert.equal((await outbox.list())[0].state, "pending");
  server.mode = "ok";
  await tick(3000);
  assert.deepEqual([...new Set(server.calls)], [entry.key]);
  assert.equal((await outbox.list()).length, 0);
});

test("an offline network error stops the pass so the rest are not hammered", async () => {
  const { outbox, server } = rig();
  server.mode = "down";
  await outbox.add(row(1)); await outbox.add(row(2)); await outbox.add(row(3));
  await outbox.flush();
  assert.equal(server.calls.length, 1);
});

test("records are sent oldest first", async () => {
  const { outbox, server, clock } = rig();
  const a = await outbox.add(row(1)); clock.t += 10;
  const b = await outbox.add(row(2)); clock.t += 10;
  const c = await outbox.add(row(3));
  await outbox.flush();
  assert.deepEqual(server.calls, [a.key, b.key, c.key]);
});

test("discard removes a record and onChange hears about every change", async () => {
  const store = memoryStore();
  const seen = [];
  const outbox = createOutbox({ store, send: async () => ({ status: 201 }), onChange: (l) => seen.push(l.length), uuid: (() => { let i = 0; return () => `k${++i}`; })() });
  const e = await outbox.add(row(1));
  await outbox.discard(e.key);
  assert.deepEqual(seen, [1, 0]);
});

test("submit returns early with sent false when the answer is slow, and the send still finishes", async () => {
  const clock = { timers: [] };
  let release;
  const outbox = createOutbox({
    store: memoryStore(),
    send: () => new Promise((resolve) => { release = () => resolve({ status: 201 }); }),
    setTimer: (fn) => { const t = { fn }; clock.timers.push(t); return t; }, clearTimer() {},
    uuid: () => "slow-1",
  });
  const pending = outbox.submit(row(1), { waitMs: 6000 });
  await settle(); await settle();
  clock.timers.at(-1).fn();                       // the 6 s patience runs out
  const { sent } = await pending;
  assert.equal(sent, false);
  assert.equal((await outbox.list()).length, 1);
  release();
  await settle(); await settle();
  assert.equal((await outbox.list()).length, 0);
});

test("fetchSender marks offline and retried /api/entries payloads as offline with client_created_at", async () => {
  const seen = [];
  const fakeFetch = async (url, opts) => {
    seen.push({ url, headers: opts.headers, body: JSON.parse(opts.body) });
    return { status: 201, headers: { get: () => null }, json: async () => ({ id: 1 }) };
  };
  const sender = fetchSender({ fetch: fakeFetch });
  const createdAt = Date.UTC(2026, 11, 7, 10, 30, 45, 789);
  await sender({ key: "k-online", endpoint: "/api/entries", payload: { station_id: "s1", register_id: "r1", values: {}, source: "manual" }, createdAt, attempts: 0, queuedOffline: false });
  await sender({ key: "k-offline", endpoint: "/api/entries", payload: { station_id: "s1", register_id: "r1", values: {}, source: "manual" }, createdAt, attempts: 0, queuedOffline: true });
  await sender({ key: "k-retry", endpoint: "/api/entries", payload: { station_id: "s1", register_id: "r1", values: {}, source: "manual" }, createdAt, attempts: 1, queuedOffline: false });

  assert.equal(seen[0].body.source, "manual");
  assert.equal("client_created_at" in seen[0].body, false);
  for (const sent of seen.slice(1)) {
    assert.equal(sent.body.source, "offline");
    assert.equal(sent.body.client_created_at, "2026-12-07T10:30:45Z");
  }
});
