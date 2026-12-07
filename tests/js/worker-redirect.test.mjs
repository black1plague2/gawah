import test from "node:test";
import assert from "node:assert/strict";
import { safeNext, afterWorkerLogin } from "../../web/accounts/redirect.js";

test("safeNext keeps only same-site paths", () => {
  assert.equal(safeNext("/s/press-1"), "/s/press-1");
  assert.equal(safeNext("/s/press-1?register=qc"), "/s/press-1?register=qc");
  for (const bad of ["//evil.example", "/\\evil.example", "https://evil.example", "javascript:alert(1)", "s/press-1", "", null, undefined, 5, "/a\nb", "/" + "x".repeat(400)]) {
    assert.equal(safeNext(bad), null, String(bad));
  }
});

test("a worker goes to next when it is safe", () => {
  assert.equal(afterWorkerLogin({ next: "/s/press-1", demo: false }), "/s/press-1");
  assert.equal(afterWorkerLogin({ next: "/s/press-1", demo: true }), "/s/press-1");
});

test("an unsafe next is ignored", () => {
  assert.equal(afterWorkerLogin({ next: "//evil.example", demo: false, lastStation: "press-1" }), "/s/press-1");
  assert.equal(afterWorkerLogin({ next: "https://evil.example", demo: true }), "/operator");
});

test("default: demo factory keeps /operator, pilot factory goes to the worker app", () => {
  assert.equal(afterWorkerLogin({ next: null, demo: true, lastStation: "press-1" }), "/operator");
  assert.equal(afterWorkerLogin({ next: null, demo: false, lastStation: "press-1" }), "/s/press-1");
  assert.equal(afterWorkerLogin({ next: null, demo: false, lastStation: "../etc" }), "/worker-ui/");
  assert.equal(afterWorkerLogin({ next: null, demo: false }), "/worker-ui/");
});

test("a new owner goes to setup, others to the team page", async () => {
  const { afterOwnerLogin } = await import("../../web/accounts/redirect.js");
  assert.equal(afterOwnerLogin({ role: "owner", stationCount: 0 }), "/setup");
  assert.equal(afterOwnerLogin({ role: "owner", stationCount: 3 }), "/team");
  assert.equal(afterOwnerLogin({ role: "owner", stationCount: null }), "/team");
  assert.equal(afterOwnerLogin({ role: "supervisor", stationCount: 0 }), "/team");
});
