import test from "node:test";
import assert from "node:assert/strict";
import { connectionState, outcomeFor, stationFromQr, stationFromPath, readBack, todayLine, TEXT } from "../../web/worker/state.js";

const ORIGIN = "https://gawah.example";

test("connectionState: online, queued and offline", () => {
  assert.equal(connectionState({ online: true, queued: 0 }).dot, "green");
  assert.equal(connectionState({ online: true }).kind, "online");
  const q = connectionState({ online: true, queued: 3 });
  assert.deepEqual([q.kind, q.dot, q.queued], ["queued", "amber", 3]);
  const off = connectionState({ online: false, queued: 2 });
  assert.deepEqual([off.kind, off.dot, off.queued], ["offline", "red", 2]);
  assert.equal(connectionState({ online: true, queued: -4 }).kind, "online");
  assert.equal(connectionState({ online: true, queued: NaN }).kind, "online");
  assert.equal(connectionState().kind, "online");
});

test("outcomeFor: saved, not sent and refused", () => {
  const saved = outcomeFor({ sent: true });
  assert.deepEqual([saved.kind, saved.tone, saved.review], ["saved", "ok", false]);
  assert.deepEqual(saved.text, TEXT.saved);
  const review = outcomeFor({ sent: true, status: "needs_review" });
  assert.deepEqual([review.kind, review.tone, review.review], ["saved", "warn", true]);
  const queued = outcomeFor({ sent: false });
  assert.deepEqual([queued.kind, queued.text], ["queued", TEXT.queued]);
  // a refusal is never described as "will send later", even if the record also looks sent
  const refused = outcomeFor({ sent: false, refused: true });
  assert.deepEqual([refused.kind, refused.tone, refused.text], ["refused", "bad", TEXT.refused]);
  assert.equal(outcomeFor({ sent: true, refused: true }).kind, "refused");
});

test("stationFromQr accepts only same-origin /s/<id> links", () => {
  assert.equal(stationFromQr(`${ORIGIN}/s/oven-line`, ORIGIN), "oven-line");
  assert.equal(stationFromQr(`${ORIGIN}/s/oven-line/`, ORIGIN), "oven-line");
  assert.equal(stationFromQr(`  ${ORIGIN}/s/line_2  `, ORIGIN), "line_2");
  assert.equal(stationFromQr("/s/press-1", ORIGIN), "press-1");
  assert.equal(stationFromQr("https://evil.example/s/oven-line", ORIGIN), null);
  assert.equal(stationFromQr("http://gawah.example/s/oven-line", ORIGIN), null);
  assert.equal(stationFromQr("javascript:alert(1)", ORIGIN), null);
  assert.equal(stationFromQr("data:text/html,<script>1</script>", ORIGIN), null);
  assert.equal(stationFromQr(`${ORIGIN}/operator`, ORIGIN), null);
  assert.equal(stationFromQr(`${ORIGIN}/s/Bad_Id`, ORIGIN), null);
  assert.equal(stationFromQr(`${ORIGIN}/s/a/b`, ORIGIN), null);
  assert.equal(stationFromQr(`${ORIGIN}/s/${"a".repeat(65)}`, ORIGIN), null);
  assert.equal(stationFromQr(`${ORIGIN}/s/x` + "a".repeat(400), ORIGIN), null);
  assert.equal(stationFromQr("hello world", ORIGIN), null);
  assert.equal(stationFromQr("", ORIGIN), null);
  assert.equal(stationFromQr(null, ORIGIN), null);
  assert.equal(stationFromQr(42, ORIGIN), null);
});

test("stationFromPath reads the id from the page address", () => {
  assert.equal(stationFromPath("/s/oven-line"), "oven-line");
  assert.equal(stationFromPath("/worker"), null);
  assert.equal(stationFromPath("/s/UPPER"), null);
  assert.equal(stationFromPath(undefined), null);
});

const schema = {
  fields: [
    { key: "machine", type: "choice", label_hi: "मशीन", label_en: "Machine", choices: [{ value: "P1", label_en: "Press 1", label_hi: "प्रेस 1" }, { value: "P2", label_en: "P2", label_hi: "P2" }] },
    { key: "ok", type: "yes_no", label_hi: "ठीक", label_en: "OK" },
    { key: "downtime_min", type: "number", unit: "min", label_hi: "रुका", label_en: "Downtime" },
    { key: "note", type: "text", label_hi: "नोट", label_en: "Note" },
  ],
};

test("readBack describes a non-production register, skipping empty fields", () => {
  const lines = readBack(schema, { machine: "P1", ok: false, downtime_min: 20, note: "" });
  assert.deepEqual(lines.map((l) => l.key), ["machine", "ok", "downtime_min"]);
  assert.equal(lines[0].text, "प्रेस 1 · Press 1");
  assert.equal(lines[1].text, "नहीं · No");
  assert.equal(lines[2].text, "20 min");
  assert.equal(readBack(schema, { machine: "P2" })[0].text, "P2");
  assert.equal(readBack(schema, { machine: "unknown" })[0].text, "unknown");
  assert.equal(readBack(schema, { ok: "yes" })[0].text, "हाँ · Yes");
  assert.deepEqual(readBack(schema, {}), []);
  assert.deepEqual(readBack(null, { a: 1 }), []);
});

test("todayLine in Hindi and English", () => {
  assert.equal(todayLine(0, "en"), "0 records completed today");
  assert.equal(todayLine(1, "en"), "1 record completed today");
  assert.equal(todayLine(12, "en"), "12 records completed today");
  assert.equal(todayLine(12, "hi"), "आज 12 रिकॉर्ड पूरे हुए");
  assert.equal(todayLine(5), "आज 5 रिकॉर्ड पूरे हुए");
  assert.equal(todayLine(null, "en"), "Records completed today: no data yet");
  assert.equal(todayLine(-1, "hi"), "आज के रिकॉर्ड: अभी कोई जानकारी नहीं");
  assert.equal(todayLine(2.5, "en"), "Records completed today: no data yet");
});

import { createReachability, watchSender } from "../../web/worker/state.js";

test("connectionState: Wi-Fi but our server unreachable is amber, never green", () => {
  const s = connectionState({ online: true, queued: 0, reachable: false });
  assert.deepEqual([s.kind, s.dot], ["unreachable", "amber"]);
  assert.deepEqual(s.label, TEXT.offline);
  assert.equal(connectionState({ online: true, reachable: false, queued: 2 }).queued, 2);
  assert.equal(connectionState({ online: false, reachable: false }).dot, "red");
  assert.equal(connectionState({ online: true, reachable: true }).dot, "green");
  assert.equal(connectionState({ online: true }).dot, "green");
});

test("createReachability: a failed ping flips it, a good one flips it back, and only changes are announced", async () => {
  const seen = [];
  let up = true, throws = false;
  const r = createReachability({ ping: async () => { if (throws) throw new TypeError("x"); return up; }, onChange: (v) => seen.push(v) });
  assert.equal(r.reachable, true);
  await r.check();
  assert.deepEqual(seen, []);
  up = false; await r.check();
  assert.equal(r.reachable, false);
  await r.check();
  throws = true; await r.check();
  assert.deepEqual(seen, [false]);
  throws = false; up = true; await r.check();
  assert.deepEqual([r.reachable, seen], [true, [false, true]]);
});

test("createReachability: start pings now and on a timer, stop clears it", () => {
  const calls = [];
  const timers = { setInterval: (fn, ms) => { calls.push(["set", ms]); return 7; }, clearInterval: (h) => calls.push(["clear", h]) };
  let pings = 0;
  const r = createReachability({ ping: async () => { pings += 1; return true; }, timers });
  r.start(); r.start();
  assert.deepEqual(calls, [["set", 20000]]);
  assert.equal(pings, 1);
  r.stop();
  assert.deepEqual(calls[1], ["clear", 7]);
});

test("watchSender reports a thrown send and a gateway error as unreachable, anything else as reachable", async () => {
  const reports = [];
  const bad = watchSender(async () => { throw new TypeError("Failed to fetch"); }, (ok) => reports.push(ok));
  await assert.rejects(bad({}));
  await watchSender(async () => ({ status: 503 }), (ok) => reports.push(ok))({});
  await watchSender(async () => ({ status: 422 }), (ok) => reports.push(ok))({});
  await watchSender(async () => ({ status: 201 }), (ok) => reports.push(ok))({});
  assert.deepEqual(reports, [false, false, true, true]);
});
