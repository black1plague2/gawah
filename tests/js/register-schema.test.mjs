import test from "node:test";
import assert from "node:assert/strict";
import { productionRegister, fromStationApi, validate, toPayload, summarise } from "../../web/station/register-schema.js";

const station = { id: "oven-line", machines: [{ name: "Oven 1", name_hi: "ओवन 1" }, { name: "Oven 2", name_hi: "ओवन 2" }] };
const good = { batch_no: "12", machine: "Oven 1", temperature_c: "180", rejects: "3" };

test("production register describes the four current fields", () => {
  const s = productionRegister(station);
  assert.deepEqual(s.fields.map((f) => f.key), ["batch_no", "machine", "temperature_c", "rejects"]);
  assert.equal(s.endpoint, "/api/rows");
  assert.deepEqual(s.fields[1].choices.map((c) => c.value), ["Oven 1", "Oven 2"]);
});

test("a complete form turns into typed values and an /api/rows body", () => {
  const s = productionRegister(station);
  const { values, errors } = validate(s, good);
  assert.deepEqual(errors, {});
  assert.deepEqual(values, { batch_no: 12, machine: "Oven 1", temperature_c: 180, rejects: 3 });
  assert.deepEqual(toPayload(s, values, station), {
    station_id: "oven-line", batch_no: 12, machine: "Oven 1", temperature_c: 180, rejects: 3, transcript: "Manual entry", source: "manual",
  });
});

test("missing, fractional, out-of-range and unknown values are each rejected per field", () => {
  const s = productionRegister(station);
  const { errors } = validate(s, { batch_no: "", machine: "Oven 9", temperature_c: "500", rejects: "1.5" });
  assert.deepEqual(Object.keys(errors).sort(), ["batch_no", "machine", "rejects", "temperature_c"]);
  assert.match(errors.batch_no.hi, /भरें/);
});

test("zero is a real value for rejects, not 'missing'", () => {
  const { values, errors } = validate(productionRegister(station), { ...good, rejects: "0" });
  assert.deepEqual(errors, {});
  assert.equal(values.rejects, 0);
});

test("summary line for the Not-sent-yet list", () => {
  const s = productionRegister(station);
  assert.equal(summarise(s, validate(s, good).values), "Batch 12 · Machine Oven 1 · Temp 180°C");
});

test("phase 2: a register from GET /api/stations/{id} builds the same form and targets /api/entries", () => {
  const s = fromStationApi({
    station: { id: "m3" },
    register: { id: "qc", version: 4, fields: [
      { key: "weight", type: "number", label_en: "Weight", label_hi: "वज़न", unit: "kg", required: true, min: 0, max: 50 },
      { key: "result", type: "choice", label_en: "Result", choices: ["ok", { value: "bad", label_en: "Bad" }], required: true },
      { key: "note", type: "text", label_en: "Note" },
    ] },
  });
  assert.equal(s.endpoint, "/api/entries");
  const { values, errors } = validate(s, { weight: "12.5", result: "bad", note: "" });
  assert.deepEqual(errors, {});
  assert.deepEqual(values, { weight: 12.5, result: "bad" });
  assert.deepEqual(toPayload(s, values, { id: "m3" }), { station_id: "m3", register_id: "qc", register_version: 4, values, source: "manual" });
  assert.ok(validate(s, { weight: "99", result: "ok" }).errors.weight);
});
