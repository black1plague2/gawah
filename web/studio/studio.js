import { fromStationApi, validate as validatePreview } from "/station/register-schema.js";
import {
  BUILTIN_IDS,
  FIELD_TYPES,
  createBlankField,
  createBlankRegister,
  fromTemplateJson,
  moveField,
  slugify,
  toPreviewStationData,
  toTemplatePayload,
  validateDraft,
} from "/studio/studio-model.js";

const L = window.GawahLang;
const p = (en, hi) => L.pick(en, hi);
const bi = (text) => L.splitBi(text);

const msgEl = document.getElementById("studio-msg");
const whoEl = document.getElementById("who");
const registerListEl = document.getElementById("register-list");
const templateListEl = document.getElementById("template-list");
const versionBadgeEl = document.getElementById("editor-version-badge");
const builtinNoteEl = document.getElementById("builtin-note");
const builtinCopyWrapEl = document.getElementById("builtin-copy-wrap");
const copyBuiltinBtn = document.getElementById("copy-builtin-btn");

const regIdEl = document.getElementById("reg-id");
const regNameEnEl = document.getElementById("reg-name-en");
const regNameHiEl = document.getElementById("reg-name-hi");
const errRegIdEl = document.getElementById("err-reg-id");
const errRegNameEnEl = document.getElementById("err-reg-name-en");
const errRegFieldsEl = document.getElementById("err-reg-fields");

const fieldsListEl = document.getElementById("fields-list");
const addFieldBtn = document.getElementById("add-field-btn");
const newBlankBtn = document.getElementById("new-blank-btn");
const photoInput = document.getElementById("photo-input");
const photoBtn = document.getElementById("photo-btn");
const photoMsg = document.getElementById("photo-msg");
const photoNotes = document.getElementById("photo-notes");
const publishBtn = document.getElementById("publish-btn");

const previewForm = document.getElementById("preview-form");
const previewTitleEl = document.getElementById("preview-title");
const previewFieldsEl = document.getElementById("preview-fields");
const previewResultEl = document.getElementById("preview-result");

const publishDialog = document.getElementById("publish-dialog");
const publishDialogBody = document.getElementById("publish-dialog-body");
const publishCancelBtn = document.getElementById("publish-cancel");
const publishConfirmBtn = document.getElementById("publish-confirm");

let registers = [];
let templates = [];
let draft = createBlankRegister();
let lastValidation = { valid: true, registerErrors: {}, fieldErrors: [] };
let canEdit = false;

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (v === true) node.setAttribute(k, "");
    else if (v !== false && v != null) node.setAttribute(k, v);
  }
  for (const child of children.flat()) {
    if (child != null) node.append(child);
  }
  return node;
}

let lastNotice = { kind: "", text: "" };
function showNotice(kind, text) {
  lastNotice = { kind, text };
  msgEl.dataset.kind = kind;
  msgEl.textContent = bi(text);
  msgEl.hidden = !text;
}

function setFieldError(errEl, inputEl, message) {
  errEl.textContent = message ? bi(message) : "";
  errEl.hidden = !message;
  if (inputEl) inputEl.setAttribute("aria-invalid", message ? "true" : "false");
}

function renderRegisterPicker() {
  registerListEl.replaceChildren();
  for (const r of registers) {
    const btn = el(
      "button",
      {
        type: "button",
        class: "picker-btn",
        "aria-current": !draft.isNew && draft.id === r.id ? "true" : "false",
      },
      el("span", {}, p(r.name_en, r.name_hi || r.name_en)),
      el("small", {}, `v${r.version}${r.builtin ? p(" · built-in", " · पहले से बना") : ""}`)
    );
    btn.addEventListener("click", () => {
      draft = fromTemplateJson(r);
      lastValidation = { valid: true, registerErrors: {}, fieldErrors: [] };
      showNotice("", "");
      renderAll();
    });
    registerListEl.append(btn);
  }
}

function renderTemplatePicker() {
  templateListEl.replaceChildren();
  for (const t of templates) {
    const btn = el(
      "button",
      { type: "button", class: "tpl-btn", disabled: !canEdit },
      el("span", {}, p(t.name_en, t.name_hi || t.name_en))
    );
    btn.addEventListener("click", () => createFromTemplate(t));
    templateListEl.append(btn);
  }
}

async function createFromTemplate(tpl) {
  if (!canEdit) return;
  showNotice("", "");
  const res = await fetch("/api/registers/from-template", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ template_id: tpl.id }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showNotice("error", data.message || "Could not create from template. / टेम्पलेट से रजिस्टर नहीं बन सका।");
    return;
  }
  await loadRegisters(data.id);
  showNotice("ok", `Created '${data.name_en}' (v${data.version}) from template. Edit fields and publish when ready. / टेम्पलेट से नया रजिस्टर तैयार है।`);
}

const PHOTO_MAX_BYTES = 5 * 1024 * 1024;

function showPhoto(kind, text, notes = []) {
  photoMsg.dataset.kind = kind;
  photoMsg.textContent = bi(text);
  photoMsg.hidden = !text;
  photoNotes.replaceChildren(...notes.map((n) => el("li", {}, String(n))));
  photoNotes.hidden = notes.length === 0;
}

async function draftFromPhoto() {
  if (!canEdit) return;
  const file = photoInput.files && photoInput.files[0];
  if (!file) {
    showPhoto("error", "Choose or take a photo first. / पहले फ़ोटो चुनें या खींचें।");
    return;
  }
  if (file.size > PHOTO_MAX_BYTES) {
    showPhoto("error", "The photo is over 5 MB. Take it again at a lower quality. / फ़ोटो 5 MB से बड़ी है। कम क्वालिटी में दोबारा लें।");
    return;
  }
  photoBtn.disabled = true;
  showPhoto("", "Reading your register... this can take up to a minute. / रजिस्टर पढ़ा जा रहा है... एक मिनट तक लग सकता है।");
  try {
    const body = new FormData();
    body.append("file", file, file.name || "register.jpg");
    const res = await fetch("/api/registers/draft-from-photo", {
      method: "POST",
      credentials: "same-origin",
      body,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showPhoto("error", data.message || "Could not read the photo. / फ़ोटो पढ़ी नहीं जा सकी।", data.notes || []);
      return;
    }
    draft = fromTemplateJson(data.template, { asCopy: true });
    draft.id = data.template.id;
    draft.name_en = data.template.name_en;
    lastValidation = { valid: true, registerErrors: {}, fieldErrors: [] };
    photoInput.value = "";
    renderAll();
    showNotice("ok", "Draft ready from your photo. It is NOT saved yet: check every field, then press Publish. / फ़ोटो से ड्राफ़्ट तैयार है। अभी सेव नहीं हुआ: हर खाना जाँचें, फिर Publish दबाएँ।");
    showPhoto("", "", data.notes || []);
    if (data.notes && data.notes.length) {
      showPhoto("ok", "Please check these points: / कृपया ये बातें जाँचें:", data.notes);
    }
  } catch {
    showPhoto("error", "Network problem. Try again. / नेटवर्क की दिक्कत। दोबारा कोशिश करें।");
  } finally {
    photoBtn.disabled = !canEdit;
  }
}

photoBtn.addEventListener("click", draftFromPhoto);
photoInput.addEventListener("change", () => {
  const f = photoInput.files && photoInput.files[0];
  document.getElementById("photo-name").textContent = f ? f.name : "";
});

function renderMeta() {
  const locked = draft.builtin || !canEdit;
  regIdEl.value = draft.id;
  regIdEl.disabled = !draft.isNew || locked;
  regNameEnEl.value = draft.name_en;
  regNameEnEl.disabled = locked;
  regNameHiEl.value = draft.name_hi;
  regNameHiEl.disabled = locked;

  builtinNoteEl.hidden = !draft.builtin;
  builtinCopyWrapEl.hidden = !draft.builtin || !canEdit;
  addFieldBtn.disabled = locked;
  publishBtn.disabled = locked;

  if (draft.isNew) {
    versionBadgeEl.textContent = p("New draft", "नया ड्राफ़्ट");
  } else {
    versionBadgeEl.textContent = p(`Version ${draft.version}${draft.builtin ? " (built-in)" : ""}`, `संस्करण ${draft.version}${draft.builtin ? " (पहले से बना)" : ""}`);
  }

  const rErr = lastValidation.registerErrors || {};
  setFieldError(errRegIdEl, regIdEl, rErr.id);
  setFieldError(errRegNameEnEl, regNameEnEl, rErr.name_en);
  setFieldError(errRegFieldsEl, null, rErr.fields);
}

function renderFieldCard(f, index) {
  const locked = draft.builtin || !canEdit;
  const fErr = (lastValidation.fieldErrors && lastValidation.fieldErrors[index]) || {};

  const card = el("div", { class: "field-card", "data-field-index": String(index) });
  const upBtn = el("button", { type: "button", class: "btn btn--mini", disabled: locked || index === 0, "aria-label": p("Move field up", "खाना ऊपर करें") }, "↑");
  const downBtn = el("button", { type: "button", class: "btn btn--mini", disabled: locked || index === draft.fields.length - 1, "aria-label": p("Move field down", "खाना नीचे करें") }, "↓");
  const delBtn = el("button", { type: "button", class: "btn btn--mini", disabled: locked || draft.fields.length <= 1, "aria-label": p("Remove field", "खाना हटाएँ") }, "×");

  upBtn.addEventListener("click", () => {
    draft.fields = moveField(draft.fields, index, -1);
    renderFields();
    renderPreview();
  });
  downBtn.addEventListener("click", () => {
    draft.fields = moveField(draft.fields, index, 1);
    renderFields();
    renderPreview();
  });
  delBtn.addEventListener("click", () => {
    if (draft.fields.length <= 1) return;
    draft.fields.splice(index, 1);
    renderFields();
    renderPreview();
  });

  const head = el(
    "div",
    { class: "field-head" },
    el("span", { class: "field-title" }, `${index + 1}. ${p(f.label_en, f.label_hi || f.label_en) || f.key || p("Field", "खाना")}`),
    el("div", { class: "field-acts" }, upBtn, downBtn, delBtn)
  );

  // Inputs
  const keyIn = el("input", { type: "text", maxlength: "40", value: f.key, disabled: locked, placeholder: p("e.g. temperature_c", "जैसे temperature_c"), "aria-invalid": fErr.key ? "true" : "false" });
  const keyErr = el("p", { class: "fld-err", hidden: !fErr.key }, fErr.key || "");
  keyIn.addEventListener("input", () => {
    f.key = keyIn.value;
    renderPreview();
  });

  const labelEnIn = el("input", { type: "text", maxlength: "80", value: f.label_en, disabled: locked, placeholder: p("English label", "अंग्रेज़ी नाम"), "aria-invalid": fErr.label_en ? "true" : "false" });
  const labelEnErr = el("p", { class: "fld-err", hidden: !fErr.label_en }, fErr.label_en || "");
  labelEnIn.addEventListener("input", () => {
    const oldSlug = slugify(f.label_en, "");
    f.label_en = labelEnIn.value;
    if (draft.isNew && (!f.key || f.key.startsWith("field_") || f.key === oldSlug)) {
      const nextSlug = slugify(f.label_en, f.key || `field_${index + 1}`);
      f.key = nextSlug;
      keyIn.value = nextSlug;
    }
    renderPreview();
  });

  const labelHiIn = el("input", { type: "text", maxlength: "80", value: f.label_hi, disabled: locked, placeholder: p("Hindi label", "हिन्दी नाम"), dir: "auto" });
  labelHiIn.addEventListener("input", () => {
    f.label_hi = labelHiIn.value;
    renderPreview();
  });

  const typeSel = el("select", { disabled: locked });
  for (const t of FIELD_TYPES) {
    const opt = el("option", { value: t.value }, p(t.label_en, t.label_hi));
    if (f.type === t.value) opt.selected = true;
    typeSel.append(opt);
  }
  typeSel.addEventListener("change", () => {
    f.type = typeSel.value;
    if (f.type !== "number") f.witness = false;
    renderFields();
    renderPreview();
  });

  const aliasIn = el("input", { type: "text", value: f.spokenAliasesText, disabled: locked, placeholder: p("temp, tapman, तापमान", "temp, tapman, तापमान"), dir: "auto" });
  aliasIn.addEventListener("input", () => { f.spokenAliasesText = aliasIn.value; });

  const reqCheck = el("input", { type: "checkbox", checked: f.required, disabled: locked });
  reqCheck.addEventListener("change", () => {
    f.required = reqCheck.checked;
    renderPreview();
  });

  const grid = el(
    "div",
    { class: "form-grid" },
    el("div", { class: "fld" }, el("label", {}, p("Field code", "खाने का कोड")), keyIn, keyErr),
    el("div", { class: "fld" }, el("label", {}, p("Name in English", "अंग्रेज़ी नाम")), labelEnIn, labelEnErr),
    el("div", { class: "fld" }, el("label", {}, p("Name in Hindi", "हिन्दी नाम")), labelHiIn),
    el("div", { class: "fld" }, el("label", {}, p("Type", "प्रकार")), typeSel),
    el("div", { class: "fld" }, el("label", {}, p("Words people say", "बोलने के शब्द")), aliasIn)
  );

  const checks = el(
    "div",
    { class: "check-row" },
    el("label", { class: "check-lbl" }, reqCheck, p("Required", "ज़रूरी"))
  );

  card.append(head, grid, checks);

  if (f.type === "number") {
    const unitIn = el("input", { type: "text", maxlength: "20", value: f.unit, disabled: locked, placeholder: p("°C, kg, pcs", "°C, kg, पीस") });
    unitIn.addEventListener("input", () => { f.unit = unitIn.value; renderPreview(); });

    const spokenUnitsIn = el("input", { type: "text", value: f.spokenUnitsText, disabled: locked, placeholder: p("degree, डिग्री", "degree, डिग्री") });
    spokenUnitsIn.addEventListener("input", () => { f.spokenUnitsText = spokenUnitsIn.value; });

    const minIn = el("input", { type: "number", step: "any", value: f.min, disabled: locked, placeholder: "0", "aria-invalid": fErr.min ? "true" : "false" });
    const minErr = el("p", { class: "fld-err", hidden: !fErr.min }, fErr.min || "");
    minIn.addEventListener("input", () => { f.min = minIn.value; renderPreview(); });

    const maxIn = el("input", { type: "number", step: "any", value: f.max, disabled: locked, placeholder: "400", "aria-invalid": fErr.max ? "true" : "false" });
    const maxErr = el("p", { class: "fld-err", hidden: !fErr.max }, fErr.max || "");
    maxIn.addEventListener("input", () => { f.max = maxIn.value; renderPreview(); });

    const intCheck = el("input", { type: "checkbox", checked: f.integer, disabled: locked });
    intCheck.addEventListener("change", () => {
      f.integer = intCheck.checked;
      renderPreview();
    });

    const dialCheck = el("input", { type: "checkbox", checked: f.witness, disabled: locked });
    dialCheck.addEventListener("change", () => {
      f.witness = dialCheck.checked;
      if (f.witness) {
        f.integer = true;
        intCheck.checked = true;
      }
      renderFields();
      renderPreview();
    });

    const witnessErr = el("p", { class: "fld-err", hidden: !fErr.witness }, fErr.witness || "");
    checks.append(
      el("label", { class: "check-lbl" }, intCheck, p("Whole numbers only", "सिर्फ़ पूरी संख्या")),
      el("label", { class: "check-lbl" }, dialCheck, p("Check with a dial photo", "डायल फ़ोटो से जाँच"))
    );

    const numGrid = el(
      "div",
      { class: "form-grid" },
      el("div", { class: "fld" }, el("label", {}, p("Unit", "इकाई")), unitIn),
      el("div", { class: "fld" }, el("label", {}, p("Units people say", "बोली जाने वाली इकाई")), spokenUnitsIn),
      el("div", { class: "fld" }, el("label", {}, p("Lowest allowed", "सबसे कम मान्य")), minIn, minErr),
      el("div", { class: "fld" }, el("label", {}, p("Highest allowed", "सबसे ज़्यादा मान्य")), maxIn, maxErr)
    );
    if (f.witness) {
      const tolIn = el("input", { type: "number", step: "any", min: "0", value: f.tolerance, disabled: locked, placeholder: "5" });
      tolIn.addEventListener("input", () => { f.tolerance = tolIn.value; });
      numGrid.append(el("div", { class: "fld" }, el("label", {}, p("Dial tolerance (+/-)", "डायल अंतर (+/-)")), tolIn));
    }

    const rMinIn = el("input", { type: "number", step: "any", value: f.ruleMin, disabled: locked, placeholder: p("e.g. 150", "जैसे 150") });
    const rMaxIn = el("input", { type: "number", step: "any", value: f.ruleMax, disabled: locked, placeholder: p("e.g. 200", "जैसे 200") });
    rMinIn.addEventListener("input", () => { f.ruleMin = rMinIn.value; renderPreview(); });
    rMaxIn.addEventListener("input", () => { f.ruleMax = rMaxIn.value; renderPreview(); });
    const ruleErr = el("p", { class: "fld-err", hidden: !fErr.rule }, fErr.rule || "");

    const ruleBox = el(
      "div",
      { class: "rule-box" },
      el("h3", {}, p("Send to a supervisor when the value is outside this range", "इस सीमा से बाहर होने पर सुपरवाइज़र जाँच")),
      el(
        "div",
        { class: "rule-row" },
        el("div", { class: "fld" }, el("label", {}, p("From", "से")), rMinIn),
        el("div", { class: "fld" }, el("label", {}, p("To", "तक")), rMaxIn)
      ),
      ruleErr
    );

    card.append(witnessErr, numGrid, ruleBox);
  } else if (f.type === "choice") {
    const useMachines = el("input", { type: "checkbox", checked: f.choices_from === "station_machines", disabled: locked });
    useMachines.addEventListener("change", () => {
      f.choices_from = useMachines.checked ? "station_machines" : "";
      renderFields();
      renderPreview();
    });
    checks.append(el("label", { class: "check-lbl" }, useMachines, p("Use the station's machines", "स्टेशन की मशीनें लें")));

    if (f.choices_from !== "station_machines") {
      const choicesArea = el("textarea", {
        disabled: locked,
        placeholder: p("One per line: code | English | Hindi\ne.g. ok | OK | ठीक", "हर पंक्ति में एक: कोड | अंग्रेज़ी | हिन्दी\nजैसे ok | OK | ठीक"),
        "aria-invalid": fErr.choices ? "true" : "false",
      });
      choicesArea.value = f.choicesText;
      choicesArea.addEventListener("input", () => {
        f.choicesText = choicesArea.value;
        renderPreview();
      });
      const choicesErr = el("p", { class: "fld-err", hidden: !fErr.choices }, fErr.choices || "");
      card.append(el("div", { class: "fld" }, el("label", {}, p("Choices (one per line)", "विकल्प (हर पंक्ति में एक)")), choicesArea, choicesErr));
    }
  } else if (f.type === "yes_no") {
    const ruleSel = el("select", { disabled: locked });
    for (const [val, text] of [
      ["", p("No review rule", "कोई जाँच नियम नहीं")],
      ["true", p("Review when the answer is Yes", "'हाँ' पर जाँच")],
      ["false", p("Review when the answer is No", "'नहीं' पर जाँच")],
    ]) {
      const opt = el("option", { value: val }, text);
      if (f.ruleWhenBool === val) opt.selected = true;
      ruleSel.append(opt);
    }
    ruleSel.addEventListener("change", () => { f.ruleWhenBool = ruleSel.value; });
    card.append(el("div", { class: "rule-box" }, el("div", { class: "fld" }, el("label", {}, p("Supervisor review rule", "सुपरवाइज़र जाँच नियम")), ruleSel)));
  }

  return card;
}

function renderFields() {
  fieldsListEl.replaceChildren(...draft.fields.map((f, idx) => renderFieldCard(f, idx)));
}

function renderPreview() {
  previewTitleEl.textContent = p(draft.name_en || "Register preview", draft.name_hi || draft.name_en || "रजिस्टर पूर्वावलोकन");
  previewResultEl.hidden = true;
  const schema = fromStationApi(toPreviewStationData(draft));

  previewFieldsEl.replaceChildren();
  for (const f of schema.fields) {
    const rawField = draft.fields.find((x) => x.key === f.key);
    const wrap = el("div", { class: "preview-field" });
    const label = el(
      "label",
      { for: `prev-${f.key}` },
      el("span", {}, p(f.label_en, f.label_hi || f.label_en)),
      el("small", {}, f.unit ? `(${f.unit})` : "")
    );
    let input;
    if (f.type === "choice") {
      input = el("select", { id: `prev-${f.key}`, name: f.key });
      input.append(el("option", { value: "" }, "—"));
      for (const c of f.choices) {
        input.append(el("option", { value: c.value }, p(c.label_en, c.label_hi || c.label_en)));
      }
    } else if (f.type === "yes_no") {
      input = el("select", { id: `prev-${f.key}`, name: f.key });
      input.append(el("option", { value: "" }, "—"), el("option", { value: "yes" }, p("Yes", "हाँ")), el("option", { value: "no" }, p("No", "नहीं")));
    } else {
      input = el("input", {
        id: `prev-${f.key}`,
        name: f.key,
        type: "text",
        inputmode: f.type === "number" ? (f.integer ? "numeric" : "decimal") : "text",
        placeholder: f.type === "photo" ? "/photos/sample.jpg" : "",
      });
    }
    const badges = el("div", { class: "preview-badges" });
    if (rawField?.witness) badges.append(el("span", { class: "chip chip--live" }, p("Dial check", "डायल जाँच")));
    if (rawField?.ruleMin || rawField?.ruleMax) {
      badges.append(el("span", { class: "chip chip--warn" }, p(`Review outside ${rawField.ruleMin || "…"}–${rawField.ruleMax || "…"}`, `${rawField.ruleMin || "…"}–${rawField.ruleMax || "…"} से बाहर: जाँच`)));
    }
    const err = el("p", { class: "preview-err", "data-prev-err": f.key, hidden: true });
    wrap.append(label, input, badges, err);
    previewFieldsEl.append(wrap);
  }
}

function renderAll() {
  renderRegisterPicker();
  renderTemplatePicker();
  renderMeta();
  renderFields();
  renderPreview();
}

previewForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const schema = fromStationApi(toPreviewStationData(draft));
  const raw = {};
  for (const f of schema.fields) {
    const input = previewForm.elements.namedItem(f.key);
    raw[f.key] = input ? input.value : "";
  }
  const { values, errors } = validatePreview(schema, raw);
  for (const f of schema.fields) {
    const errEl = previewFieldsEl.querySelector(`[data-prev-err="${CSS.escape(f.key)}"]`);
    if (errEl) {
      const e = errors[f.key];
      errEl.textContent = e ? p(e.en, e.hi) : "";
      errEl.hidden = !e;
    }
  }
  previewResultEl.hidden = false;
  if (Object.keys(errors).length) {
    previewResultEl.dataset.kind = "error";
    previewResultEl.textContent = p("Check the highlighted fields above.", "ऊपर चिह्नित खाने जाँचें।");
  } else {
    previewResultEl.dataset.kind = "ok";
    previewResultEl.textContent = p("All good. A worker could save this:", "सब ठीक है। कर्मचारी यह सेव कर सकता है:") + " " + JSON.stringify(values);
  }
});

regIdEl.addEventListener("input", () => {
  draft.id = regIdEl.value;
});
regNameEnEl.addEventListener("input", () => {
  const prevSlug = slugify(draft.name_en, "");
  draft.name_en = regNameEnEl.value;
  if (draft.isNew && (!draft.id || draft.id === prevSlug) && !BUILTIN_IDS.has(slugify(draft.name_en, ""))) {
    draft.id = slugify(draft.name_en, "");
    regIdEl.value = draft.id;
  }
  renderPreview();
});
regNameHiEl.addEventListener("input", () => {
  draft.name_hi = regNameHiEl.value;
  renderPreview();
});

addFieldBtn.addEventListener("click", () => {
  draft.fields.push(createBlankField(draft.fields.length + 1));
  renderFields();
  renderPreview();
});

newBlankBtn.addEventListener("click", () => {
  draft = createBlankRegister();
  lastValidation = { valid: true, registerErrors: {}, fieldErrors: [] };
  showNotice("", "");
  renderAll();
});

copyBuiltinBtn.addEventListener("click", () => {
  const raw = registers.find((r) => r.id === draft.id);
  if (!raw) return;
  draft = fromTemplateJson(raw, { asCopy: true });
  draft.id = raw.id === "production" ? "production_log" : `${raw.id}_copy`;
  draft.name_en = `${raw.name_en} (${p("our copy", "हमारी कॉपी")})`;
  lastValidation = { valid: true, registerErrors: {}, fieldErrors: [] };
  showNotice("", "");
  renderAll();
});

publishBtn.addEventListener("click", () => {
  lastValidation = validateDraft(draft);
  renderMeta();
  renderFields();
  if (!lastValidation.valid) {
    showNotice("error", "Fix the errors highlighted below before publishing. / लागू करने से पहले लाल निशान वाले खाने ठीक करें।");
    return;
  }
  showNotice("", "");
  const nextVer = draft.isNew ? 1 : (draft.version || 0) + 1;
  publishDialogBody.textContent = p(`Publish '${draft.name_en}' as version ${nextVer} with ${draft.fields.length} field(s)? Entries already saved keep their old version.`, `'${draft.name_hi || draft.name_en}' को संस्करण ${nextVer} के रूप में लागू करें (${draft.fields.length} खाने)? पहले सेव हुई एंट्री पुराने संस्करण में ही रहेंगी।`);
  publishDialog.showModal();
});

publishCancelBtn.addEventListener("click", () => publishDialog.close());

publishConfirmBtn.addEventListener("click", async () => {
  publishDialog.close();
  const payload = toTemplatePayload(draft);
  const res = await fetch("/api/registers", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showNotice("error", data.message || "Could not publish the register. / रजिस्टर लागू नहीं हो सका।");
    return;
  }
  await loadRegisters(data.id);
  showNotice("ok", `Published '${data.name_en}' as version ${data.version} ✓ / संस्करण ${data.version} लागू हो गया।`);
});

async function loadRegisters(selectId = null) {
  const [regRes, tplRes] = await Promise.all([
    fetch("/api/registers", { credentials: "same-origin" }),
    fetch("/api/templates", { credentials: "same-origin" }),
  ]);
  if (regRes.ok) registers = (await regRes.json()).registers || [];
  if (tplRes.ok) templates = (await tplRes.json()).templates || [];

  const target = selectId
    ? registers.find((r) => r.id === selectId)
    : registers.find((r) => !r.builtin) || registers[0];
  if (target) {
    draft = fromTemplateJson(target);
  }
  renderAll();
}

async function init() {
  const meRes = await fetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" });
  const status = await meRes.json();
  if (status.auth_required && !status.authenticated) {
    location.assign("/signin");
    return;
  }
  canEdit = status.role === "owner" || status.role === "demo";
  whoEl.textContent = [status.factory?.name, status.user?.name].filter(Boolean).join(" · ");
  if (!canEdit) {
    showNotice("error", "Owner sign-in required to edit or publish registers. / रजिस्टर बदलने के लिए मालिक का साइन-इन ज़रूरी है।");
  }
  await loadRegisters();
}

L.onChange(() => {
  renderAll();
  showNotice(lastNotice.kind, lastNotice.text);
});

init();
