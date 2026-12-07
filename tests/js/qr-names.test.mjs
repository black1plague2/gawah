import test from "node:test";
import assert from "node:assert/strict";
import { stickerNames } from "../../web/setup/qr-names.js";

test("a station with a Hindi name prints both names", () => {
  assert.deepEqual(stickerNames({ name: "Press 1", name_hi: "प्रेस 1" }), { hi: "प्रेस 1", en: "Press 1" });
});

test("a station with no Hindi name prints the English name once", () => {
  assert.deepEqual(stickerNames({ name: "Press 1", name_hi: "" }), { hi: "", en: "Press 1" });
  assert.deepEqual(stickerNames({ name: "Press 1", name_hi: null }), { hi: "", en: "Press 1" });
  assert.deepEqual(stickerNames({ name: "Press 1" }), { hi: "", en: "Press 1" });
  assert.deepEqual(stickerNames({ name: "Press 1", name_hi: " Press 1 " }), { hi: "", en: "Press 1" });
});
