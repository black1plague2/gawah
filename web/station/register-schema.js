// registerSchema: what the manual entry form asks for, as a small adapter.
//
// Today (production register) the fields are fixed: batch, machine, temperature, rejects, and a
// record goes to POST /api/rows. Phase 2 swaps the source: `fromStationApi()` reads the register
// that GET /api/stations/{id} returns and records go to POST /api/entries. The form, the outbox and
// the validation below do not change, only which function builds the schema.
//
// Field shape follows the register template in PILOT_PLAN.md: key, label_en, label_hi, type
// (number, text, choice, yes_no), unit, choices[], required, min, max.

const NUMBER_RULES = {
  batch_no: { min: 1, max: 9999 },
  temperature_c: { min: 0, max: 400 },
  rejects: { min: 0, max: 1000 },
}; // the same ranges the server enforces on /api/rows

export function productionRegister(station) {
  const machines = (station?.machines ?? []).map((m) => ({ value: m.name, label_en: m.name, label_hi: m.name_hi ?? m.name }));
  const number = (key, label_en, label_hi, unit = null) => ({
    key, label_en, label_hi, type: "number", integer: true, unit, required: true, ...NUMBER_RULES[key],
  });
  return {
    kind: "rows", // records go to /api/rows
    id: "production", version: 1,
    station_id: station?.id ?? null,
    endpoint: "/api/rows",
    fields: [
      number("batch_no", "Batch", "बैच"),
      { key: "machine", label_en: "Machine", label_hi: "मशीन", type: "choice", required: true, choices: machines },
      number("temperature_c", "Temp", "तापमान", "°C"),
      number("rejects", "Rejects", "रिजेक्ट"),
    ],
  };
}

// Phase 2: the body of GET /api/stations/{id}: { station, register: { id, version, fields[] } }.
// Lenient on purpose: choices may be strings or { value, label_en, label_hi } objects.
export function fromStationApi(data) {
  const reg = data.register ?? data;
  return {
    kind: "entries", // records go to /api/entries
    id: reg.id, version: reg.version,
    station_id: data.station?.id ?? data.id ?? null,
    endpoint: "/api/entries",
    fields: (reg.fields ?? []).map((f) => ({
      key: f.key, type: f.type ?? "text",
      label_en: f.label_en ?? f.key, label_hi: f.label_hi ?? f.label_en ?? f.key,
      unit: f.unit ?? null, required: Boolean(f.required),
      integer: Boolean(f.integer),
      min: f.min ?? null, max: f.max ?? null,
      choices: (f.choices ?? []).map((c) => typeof c === "string" ? { value: c, label_en: c, label_hi: c } : { value: c.value ?? c.key, label_en: c.label_en ?? c.value, label_hi: c.label_hi ?? c.label_en ?? c.value }),
    })),
  };
}

const say = (en, hi) => ({ en, hi });

// Turn the raw form strings into typed values, or say what is wrong, per field.
// Returns { values, errors }; errors is empty when the form can be sent.
export function validate(schema, raw) {
  const values = {}, errors = {};
  for (const f of schema.fields) {
    const text = String(raw[f.key] ?? "").trim();
    if (text === "") {
      if (f.required) errors[f.key] = say("Fill this in", "यह भरें");
      continue;
    }
    if (f.type === "number") {
      const n = Number(text.replace(",", "."));
      if (!Number.isFinite(n) || (f.integer && !Number.isInteger(n))) { errors[f.key] = say("Enter a whole number", "पूरी संख्या लिखें"); continue; }
      if (f.min != null && n < f.min || f.max != null && n > f.max) { errors[f.key] = say(`Between ${f.min ?? "…"} and ${f.max ?? "…"}`, `${f.min ?? "…"} से ${f.max ?? "…"} के बीच`); continue; }
      values[f.key] = n;
    } else if (f.type === "choice") {
      if (!f.choices.some((c) => c.value === text)) { errors[f.key] = say("Pick one", "एक चुनें"); continue; }
      values[f.key] = text;
    } else if (f.type === "yes_no") {
      values[f.key] = text === "yes" || text === "true";
    } else {
      values[f.key] = text;
    }
  }
  return { values, errors };
}

// The request body for the register's endpoint. Both are sent through the outbox with an
// Idempotency-Key header; the body itself never carries the key.
export function toPayload(schema, values, station) {
  if (schema.kind === "rows") {
    // `typed` is the closest source /api/rows accepts: a person filled it in by hand.
    return { station_id: station.id, ...values, transcript: "Manual entry", source: "typed" };
  }
  return { station_id: station.id, register_id: schema.id, register_version: schema.version, values, source: "typed" };
}

// A one-line description for the "Not sent yet" list.
export function summarise(schema, values) {
  const first = schema.fields.filter((f) => values[f.key] != null).slice(0, 3);
  return first.map((f) => `${f.label_en} ${values[f.key]}${f.unit && f.unit !== "°C" ? ` ${f.unit}` : ""}${f.unit === "°C" ? "°C" : ""}`).join(" · ");
}
