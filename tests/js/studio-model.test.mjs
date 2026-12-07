import test from "node:test";
import assert from "node:assert/strict";
import {
  createBlankField,
  createBlankRegister,
  fromTemplateJson,
  moveField,
  slugify,
  toPreviewStationData,
  toTemplatePayload,
  validateDraft,
} from "../../web/studio/studio-model.js";
import { fromStationApi, validate as validatePreview } from "../../web/station/register-schema.js";

test("blank register starts valid with one field after naming", () => {
  const draft = createBlankRegister();
  assert.equal(validateDraft(draft).valid, false);
  draft.id = "boiler_check";
  draft.name_en = "Boiler check";
  draft.name_hi = "बॉयलर जाँच";
  assert.equal(validateDraft(draft).valid, true);
});

test("validateDraft catches duplicate keys, bad min/max, dial without integer, and missing choices", () => {
  const draft = createBlankRegister();
  draft.id = "production"; // reserved built-in
  draft.name_en = "Custom";
  draft.fields = [
    { ...createBlankField(1), key: "temp", label_en: "Temp", type: "number", min: "200", max: "100", witness: true, integer: false, ruleMin: "190", ruleMax: "150" },
    { ...createBlankField(2), key: "temp", label_en: "", type: "choice", choicesText: "" },
  ];
  const res = validateDraft(draft);
  assert.equal(res.valid, false);
  assert.match(res.registerErrors.id, /reserved/i);
  assert.match(res.fieldErrors[0].max, /greater than or equal/i);
  assert.match(res.fieldErrors[0].witness, /whole numbers/i);
  assert.match(res.fieldErrors[0].rule, /less than or equal/i);
  assert.match(res.fieldErrors[1].key, /Duplicate/i);
  assert.match(res.fieldErrors[1].label_en, /English label/i);
  assert.match(res.fieldErrors[1].choices, /at least one choice/i);
});

test("moveField reorders fields up and down without mutating bounds", () => {
  const items = [{ key: "a" }, { key: "b" }, { key: "c" }];
  assert.deepEqual(moveField(items, 0, -1).map((x) => x.key), ["a", "b", "c"]);
  assert.deepEqual(moveField(items, 2, 1).map((x) => x.key), ["a", "b", "c"]);
  assert.deepEqual(moveField(items, 1, -1).map((x) => x.key), ["b", "a", "c"]);
  assert.deepEqual(moveField(items, 0, 1).map((x) => x.key), ["b", "a", "c"]);
});

test("fromTemplateJson and toTemplatePayload round-trip rules, dial check, and strip invalid keys", () => {
  const apiTpl = {
    id: "heat_log",
    name_en: "Heat log",
    name_hi: "ताप लॉग",
    version: 2,
    fields: [
      {
        key: "temp_c",
        label_en: "Temp",
        label_hi: "तापमान",
        type: "number",
        unit: "°C",
        integer: true,
        required: true,
        min: 0,
        max: 400,
        witness: "dial",
        tolerance: 5,
        spoken_aliases: ["temp", "तापमान"],
        spoken_units: ["degree", "डिग्री"],
      },
      {
        key: "machine",
        label_en: "Machine",
        label_hi: "मशीन",
        type: "choice",
        choices_from: "station_machines",
        required: true,
        spoken_aliases: ["machine"],
      },
      {
        key: "ok",
        label_en: "OK",
        label_hi: "ठीक",
        type: "yes_no",
        required: true,
        spoken_aliases: ["ok"],
      },
    ],
    rules: [
      { id: "temp_limit", field: "temp_c", op: "outside", min: 150, max: 200, action: "needs_review", message_en: "Out", message_hi: "बाहर" },
      { id: "not_ok", field: "ok", op: "is", value: false, action: "needs_review", message_en: "Not OK", message_hi: "ठीक नहीं" },
    ],
  };

  const draft = fromTemplateJson(apiTpl);
  assert.equal(draft.fields[0].witness, true);
  assert.equal(draft.fields[0].ruleMin, "150");
  assert.equal(draft.fields[0].ruleMax, "200");
  assert.equal(draft.fields[2].ruleWhenBool, "false");

  const payload = toTemplatePayload(draft);
  assert.equal(payload.confirm_required, true);
  assert.equal(payload.fields[0].witness, "dial");
  assert.equal(payload.fields[0].tolerance, 5);
  assert.equal("min" in payload.fields[1], false);
  assert.equal("choices" in payload.fields[1], false);
  assert.equal(payload.fields[1].choices_from, "station_machines");
  assert.equal(payload.rules.length, 2);
  assert.deepEqual(payload.rules[0], {
    id: "temp_c_limit",
    field: "temp_c",
    op: "outside",
    min: 150,
    max: 200,
    action: "needs_review",
    message_en: "Out",
    message_hi: "बाहर",
  });
  assert.equal(payload.rules[1].value, false);
});

test("toPreviewStationData integrates with register-schema.js for live manual form preview", () => {
  const draft = createBlankRegister();
  draft.id = "qc_custom";
  draft.name_en = "QC Custom";
  draft.fields = [
    { ...createBlankField(1), key: "machine", label_en: "Machine", label_hi: "मशीन", type: "choice", choices_from: "station_machines", required: true },
    { ...createBlankField(2), key: "weight", label_en: "Weight", label_hi: "वज़न", type: "number", integer: false, unit: "kg", min: "1", max: "50", required: true },
  ];
  const schema = fromStationApi(toPreviewStationData(draft));
  assert.equal(schema.fields[0].choices.length, 2);
  const ok = validatePreview(schema, { machine: "Machine 1", weight: "12.5" });
  assert.deepEqual(ok.errors, {});
  assert.deepEqual(ok.values, { machine: "Machine 1", weight: 12.5 });
  const bad = validatePreview(schema, { machine: "", weight: "99" });
  assert.ok(bad.errors.machine);
  assert.ok(bad.errors.weight);
});

test("slugify creates valid lowercase slugs", () => {
  assert.equal(slugify("Quality Control #1!"), "quality_control_1");
  assert.equal(slugify("123 Test"), "test");
  assert.equal(slugify("!!!", "fallback"), "fallback");
});
