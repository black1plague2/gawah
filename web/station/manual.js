// Manual entry: a plain form built from the register schema (see register-schema.js).
// One tap from the main screen, and it opens by itself when the mic or Gemini Live fails.
// It never talks to the server itself: it hands a finished payload to onSubmit (the outbox).
import { validate, toPayload } from "/station/register-schema.js";

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

export function createManual({ dialog, getStation, getSchema, onSubmit }) {
  const form = dialog.querySelector("#manual-form");
  const fieldsBox = dialog.querySelector("#manual-fields");
  const why = dialog.querySelector("#manual-why");
  const problem = dialog.querySelector("#manual-error");
  const save = dialog.querySelector("#manual-save");
  const inputs = new Map(); // field key -> { input, error }
  let schema = null, sending = false;

  function build(prefill) {
    inputs.clear();
    fieldsBox.replaceChildren();
    for (const f of schema.fields) {
      const wrap = el("div", "manual-field");
      const id = `manual-${f.key}`;
      const label = el("label", "manual-label");
      label.htmlFor = id;
      const hi = el("span", "label-main", f.label_hi);
      hi.lang = "hi";
      const en = el("small", "label-gloss", f.unit ? `${f.label_en} (${f.unit})` : f.label_en);
      en.lang = "en";
      label.append(hi, en);
      let input;
      if (f.type === "choice") {
        input = el("select", "manual-input");
        input.append(Object.assign(el("option", null, "—"), { value: "" }));
        for (const c of f.choices) input.append(Object.assign(el("option", null, c.label_hi && c.label_hi !== c.label_en ? `${c.label_hi} · ${c.label_en}` : c.label_en), { value: c.value }));
        if (f.choices.length === 1) input.value = f.choices[0].value; // one choice only: no need to pick it
      } else if (f.type === "yes_no") {
        input = el("select", "manual-input");
        input.append(Object.assign(el("option", null, "—"), { value: "" }), Object.assign(el("option", null, "हाँ · Yes"), { value: "yes" }), Object.assign(el("option", null, "नहीं · No"), { value: "no" }));
      } else {
        input = el("input", "manual-input");
        if (f.type === "number") { input.inputMode = f.integer ? "numeric" : "decimal"; input.autocomplete = "off"; }
        input.maxLength = 200;
      }
      input.id = id;
      input.name = f.key;
      input.required = f.required;
      const value = prefill?.[f.key];
      if (value != null) input.value = String(value);
      const error = el("p", "manual-field-error");
      error.id = `${id}-error`;
      error.hidden = true;
      input.setAttribute("aria-describedby", error.id);
      wrap.append(label, input, error);
      fieldsBox.append(wrap);
      inputs.set(f.key, { input, error });
    }
  }

  function showErrors(errors) {
    let first = null;
    for (const [key, { input, error }] of inputs) {
      const e = errors[key];
      error.hidden = !e;
      error.textContent = e ? `${e.hi} · ${e.en}` : "";
      input.setAttribute("aria-invalid", String(Boolean(e)));
      if (e && !first) first = input;
    }
    first?.focus();
  }

  function open({ reason = null, prefill = null } = {}) {
    schema = getSchema();
    build(prefill);
    problem.hidden = true;
    why.hidden = !reason;
    why.textContent = reason ?? "";
    if (!dialog.open) dialog.showModal();
    const first = [...inputs.values()].find(({ input }) => !input.value)?.input ?? [...inputs.values()][0]?.input;
    first?.focus();
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (sending) return;
    const raw = Object.fromEntries([...inputs].map(([key, { input }]) => [key, input.value]));
    const { values, errors } = validate(schema, raw);
    showErrors(errors);
    if (Object.keys(errors).length) return;
    sending = true;
    save.disabled = true;
    problem.hidden = true;
    try {
      await onSubmit({ payload: toPayload(schema, values, getStation()), values, schema });
      dialog.close();
    } catch (err) {
      problem.textContent = err?.status ? `Server said: ${err.message}` : "Could not save on this phone. Try again.";
      problem.hidden = false;
    } finally {
      sending = false;
      save.disabled = false;
    }
  });
  dialog.querySelector("#manual-cancel").addEventListener("click", () => dialog.close());

  return { open, close: () => dialog.close(), isOpen: () => dialog.open };
}
