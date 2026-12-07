import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const lang = createRequire(import.meta.url)("../../web/shared/lang.js");

function memory(initial = {}) {
  const data = { ...initial };
  return { getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); }, data };
}

test("defaults to the page default and remembers the choice", () => {
  const storage = memory();
  const l = lang.create({ storage, defaultLang: "en" });
  assert.equal(l.get(), "en");
  l.set("hi");
  assert.equal(l.get(), "hi");
  assert.equal(storage.data[lang.KEY], "hi");
  assert.equal(lang.create({ storage, defaultLang: "en" }).get(), "hi");
});

test("shares the key with the worker app", () => {
  assert.equal(lang.KEY, "gawah.worker.lang");
});

test("ignores junk in storage and junk passed to set", () => {
  const l = lang.create({ storage: memory({ [lang.KEY]: "fr" }), defaultLang: "hi" });
  assert.equal(l.get(), "hi");
  l.set("xx");
  assert.equal(l.get(), "hi");
});

test("pick returns one language, English when Hindi is missing", () => {
  const l = lang.create({ storage: memory(), defaultLang: "en" });
  assert.equal(l.pick("Save", "सेव"), "Save");
  l.set("hi");
  assert.equal(l.pick("Save", "सेव"), "सेव");
  assert.equal(l.pick("Save", ""), "Save");
});

test("onChange fires once per real change and can be removed", () => {
  const l = lang.create({ storage: memory(), defaultLang: "en" });
  const seen = [];
  const off = l.onChange((v) => seen.push(v));
  l.set("en");
  l.set("hi");
  off();
  l.set("en");
  assert.deepEqual(seen, ["hi"]);
});

test("works when storage throws", () => {
  const broken = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); } };
  const l = lang.create({ storage: broken, defaultLang: "en" });
  l.set("hi");
  assert.equal(l.get(), "hi");
});

test("splitBi picks a side of an 'English / Hindi' message", () => {
  const msg = "Enter a short ID. / छोटा कोड लिखें।";
  assert.equal(lang.splitBi(msg, "en"), "Enter a short ID.");
  assert.equal(lang.splitBi(msg, "hi"), "छोटा कोड लिखें।");
  assert.equal(lang.splitBi("Yes / No", "hi"), "Yes / No");
  assert.equal(lang.splitBi("Only English", "hi"), "Only English");
});
