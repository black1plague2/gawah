// Pure state model, validation, and payload builder for Gawah Studio.
// Zero DOM dependencies so it runs in both the browser and Node unit tests.

export const BUILTIN_IDS = new Set(["production"]);
export const FIELD_TYPES = [
  { value: "number", label_en: "Number", label_hi: "संख्या" },
  { value: "text", label_en: "Text", label_hi: "लिखने वाला" },
  { value: "choice", label_en: "Choice list", label_hi: "विकल्प सूची" },
  { value: "yes_no", label_en: "Yes / No", label_hi: "हाँ / नहीं" },
  { value: "photo", label_en: "Photo", label_hi: "फ़ोटो" },
  { value: "qr", label_en: "QR scan", label_hi: "QR स्कैन" },
];

const SLUG_RE = /^[a-z][a-z0-9_-]{0,39}$/;

export function slugify(text, fallback = "field") {
  const clean = String(text || "")
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "_")
    .replace(/^[^a-z]+/, "")
    .replace(/_+/g, "_")
    .replace(/[_-]+$/, "")
    .slice(0, 40);
  return clean && SLUG_RE.test(clean) ? clean : fallback;
}

export function splitWords(input) {
  if (Array.isArray(input)) {
    return input.map((w) => String(w).trim()).filter(Boolean).slice(0, 20);
  }
  return String(input || "")
    .split(/[\n,]+/)
    .map((w) => w.trim())
    .filter(Boolean)
    .slice(0, 20);
}

function parseOptionalNumber(val) {
  if (val === "" || val === null || val === undefined) return null;
  const n = Number(val);
  return Number.isFinite(n) ? n : NaN;
}

export function createBlankField(index = 1) {
  return {
    key: `field_${index}`,
    label_en: "",
    label_hi: "",
    type: "number",
    unit: "",
    unit_hi: "",
    integer: true,
    required: true,
    min: "",
    max: "",
    witness: false,
    tolerance: "",
    dial_hint: "",
    choices_from: "",
    choicesText: "",
    choicesRaw: [],
    spokenAliasesText: "",
    spokenUnitsText: "",
    ruleMin: "",
    ruleMax: "",
    ruleOp: "outside",
    ruleWhenBool: "", // "", "true", "false" for yes_no rules
    ruleAction: "needs_review",
    ruleMessageEn: "",
    ruleMessageHi: "",
  };
}

export function createBlankRegister() {
  return {
    id: "",
    name_en: "",
    name_hi: "",
    version: 0,
    builtin: false,
    isNew: true,
    fields: [
      {
        ...createBlankField(1),
        key: "reading",
        label_en: "Reading",
        label_hi: "रीडिंग",
        spokenAliasesText: "reading, रीडिंग",
      },
    ],
    extraRules: [],
  };
}

function choicesToText(choices) {
  return (choices || [])
    .map((c) => {
      if (typeof c === "string") return c;
      if (c.label_hi && c.label_en && c.label_en !== c.value) {
        return `${c.value} | ${c.label_en} | ${c.label_hi}`;
      }
      if (c.label_hi) return `${c.value} | ${c.label_hi}`;
      return c.value;
    })
    .join("\n");
}

function parseChoicesText(text, existingRaw = []) {
  const byValue = new Map((existingRaw || []).map((c) => [c.value, c]));
  const lines = String(text || "")
    .split(/\n+/)
    .map((l) => l.trim())
    .filter(Boolean);
  // Also allow simple comma-separated values if no newlines/pipes were typed.
  const entries = lines.length === 1 && !lines[0].includes("|") && lines[0].includes(",")
    ? lines[0].split(",").map((s) => s.trim()).filter(Boolean)
    : lines;

  return entries.slice(0, 60).map((line) => {
    const parts = line.split("|").map((p) => p.trim());
    const value = parts[0].slice(0, 60);
    const prev = byValue.get(value);
    if (parts.length >= 3) {
      return {
        value,
        label_en: parts[1].slice(0, 80) || value,
        label_hi: parts[2].slice(0, 80),
        spoken_aliases: prev?.spoken_aliases ?? [],
      };
    }
    if (parts.length === 2) {
      return {
        value,
        label_en: prev?.label_en || value,
        label_hi: parts[1].slice(0, 80),
        spoken_aliases: prev?.spoken_aliases ?? [],
      };
    }
    return prev && prev.value === value
      ? { ...prev }
      : { value, label_en: value, label_hi: "", spoken_aliases: [] };
  });
}

export function fromTemplateJson(tpl, { asCopy = false } = {}) {
  const rulesByField = new Map();
  const extraRules = [];
  for (const r of tpl.rules || []) {
    if (!rulesByField.has(r.field) && ["outside", "above", "below", "is"].includes(r.op)) {
      rulesByField.set(r.field, r);
    } else {
      extraRules.push({ ...r });
    }
  }

  const fields = (tpl.fields || []).map((f) => {
    const rule = rulesByField.get(f.key);
    let ruleMin = "";
    let ruleMax = "";
    let ruleOp = "outside";
    let ruleWhenBool = "";
    if (rule) {
      if (f.type === "number" && ["outside", "above", "below"].includes(rule.op)) {
        ruleOp = rule.op;
        if (rule.min != null) ruleMin = String(rule.min);
        if (rule.max != null) ruleMax = String(rule.max);
      } else if (f.type === "yes_no" && rule.op === "is" && typeof rule.value === "boolean") {
        ruleOp = "is";
        ruleWhenBool = rule.value ? "true" : "false";
      } else {
        extraRules.push({ ...rule });
      }
    }
    return {
      key: f.key || "",
      label_en: f.label_en || "",
      label_hi: f.label_hi || "",
      type: f.type || "text",
      unit: f.unit || "",
      unit_hi: f.unit_hi || "",
      integer: Boolean(f.integer),
      required: f.required !== false,
      min: f.min != null ? String(f.min) : "",
      max: f.max != null ? String(f.max) : "",
      witness: f.witness === "dial",
      tolerance: f.tolerance != null ? String(f.tolerance) : "",
      dial_hint: f.dial_hint || "",
      choices_from: f.choices_from || "",
      choicesRaw: f.choices || [],
      choicesText: choicesToText(f.choices),
      spokenAliasesText: (f.spoken_aliases || []).join(", "),
      spokenUnitsText: (f.spoken_units || []).join(", "),
      ruleMin,
      ruleMax,
      ruleOp,
      ruleWhenBool,
      ruleAction: rule?.action || "needs_review",
      ruleMessageEn: rule?.message_en || "",
      ruleMessageHi: rule?.message_hi || "",
    };
  });

  const isBuiltin = Boolean(tpl.builtin) || BUILTIN_IDS.has(tpl.id);
  return {
    id: asCopy ? `${tpl.id}_copy` : tpl.id,
    name_en: asCopy ? `${tpl.name_en} (Copy)` : tpl.name_en,
    name_hi: tpl.name_hi || "",
    version: asCopy ? 0 : (tpl.version || 1),
    builtin: asCopy ? false : isBuiltin,
    isNew: asCopy,
    fields,
    extraRules,
  };
}

export function moveField(fields, index, delta) {
  const nextIndex = index + delta;
  if (index < 0 || index >= fields.length || nextIndex < 0 || nextIndex >= fields.length) {
    return fields;
  }
  const copy = fields.slice();
  const [item] = copy.splice(index, 1);
  copy.splice(nextIndex, 0, item);
  return copy;
}

export function validateDraft(draft) {
  const registerErrors = {};
  const id = String(draft.id || "").trim();
  if (!id) {
    registerErrors.id = "Enter a short ID (lowercase letters, numbers, _ or -). / छोटा कोड लिखें।";
  } else if (!SLUG_RE.test(id)) {
    registerErrors.id = "Start with a lowercase letter; use only a-z, 0-9, _ or - (max 40). / केवल छोटे अंग्रेज़ी अक्षर और अंक।";
  } else if (BUILTIN_IDS.has(id)) {
    registerErrors.id = "'production' is reserved. Use a new ID like production_log. / यह नाम आरक्षित है, नया नाम लिखें।";
  }

  const nameEn = String(draft.name_en || "").trim();
  if (!nameEn) {
    registerErrors.name_en = "Give this register an English name. / रजिस्टर का नाम लिखें।";
  } else if (nameEn.length > 80) {
    registerErrors.name_en = "Name must be 80 characters or fewer. / नाम 80 अक्षर से कम रखें।";
  }

  if (!draft.fields || draft.fields.length === 0) {
    registerErrors.fields = "Add at least one field. / कम से कम एक खाना जोड़ें।";
  }

  const seenKeys = new Set();
  const fieldErrors = (draft.fields || []).map((f) => {
    const errs = {};
    const key = String(f.key || "").trim();
    if (!key) {
      errs.key = "Field key is required. / खाने का कोड लिखें।";
    } else if (!SLUG_RE.test(key)) {
      errs.key = "Use lowercase letters, numbers, _ or - (start with a letter). / छोटे अंग्रेज़ी अक्षर व अंक लिखें।";
    } else if (seenKeys.has(key)) {
      errs.key = `Duplicate key '${key}'. Every field needs a unique key. / '${key}' दो बार है, अलग कोड लिखें।`;
    } else {
      seenKeys.add(key);
    }

    const labelEn = String(f.label_en || "").trim();
    if (!labelEn) {
      errs.label_en = "Enter an English label. / अंग्रेज़ी लेबल लिखें।";
    } else if (labelEn.length > 80) {
      errs.label_en = "Label must be 80 characters or fewer. / लेबल 80 अक्षर से कम रखें।";
    }

    if (f.type === "choice" && f.choices_from !== "station_machines") {
      const parsed = parseChoicesText(f.choicesText, f.choicesRaw);
      if (parsed.length === 0) {
        errs.choices = "Add at least one choice or use station machines. / कम से कम एक विकल्प जोड़ें।";
      } else if (new Set(parsed.map((c) => c.value)).size !== parsed.length) {
        errs.choices = "Choice values must be unique. / हर विकल्प अलग होना चाहिए।";
      }
    }

    if (f.type === "number") {
      const min = parseOptionalNumber(f.min);
      const max = parseOptionalNumber(f.max);
      if (Number.isNaN(min)) errs.min = "Enter a valid number. / सही संख्या लिखें।";
      if (Number.isNaN(max)) errs.max = "Enter a valid number. / सही संख्या लिखें।";
      if (Number.isFinite(min) && Number.isFinite(max) && min > max) {
        errs.max = "Max must be greater than or equal to min. / अधिकतम, न्यूनतम से बड़ा होना चाहिए।";
      }
      if (f.witness && !f.integer) {
        errs.witness = "Dial photo check requires whole numbers. / डायल फ़ोटो जाँच के लिए पूरी संख्या ज़रूरी है।";
      }
      if (f.tolerance !== "" && f.tolerance != null) {
        const tol = parseOptionalNumber(f.tolerance);
        if (Number.isNaN(tol) || tol < 0) {
          errs.witness = "Tolerance must be 0 or more. / अंतर 0 या उससे ज़्यादा लिखें।";
        }
      }
      const rMin = parseOptionalNumber(f.ruleMin);
      const rMax = parseOptionalNumber(f.ruleMax);
      if (Number.isNaN(rMin) || Number.isNaN(rMax)) {
        errs.rule = "Review limit must be a valid number. / जाँच सीमा में सही संख्या लिखें।";
      } else if (rMin !== null && rMax !== null && rMin > rMax) {
        errs.rule = "Review 'from' must be less than or equal to 'to'. / निचली सीमा ऊपरी सीमा से कम होनी चाहिए।";
      }
    }

    return errs;
  });

  const hasFieldError = fieldErrors.some((e) => Object.keys(e).length > 0);
  const hasRegisterError = Object.keys(registerErrors).length > 0;
  return { valid: !hasRegisterError && !hasFieldError, registerErrors, fieldErrors };
}

export function toTemplatePayload(draft) {
  const fields = (draft.fields || []).map((f) => {
    const out = {
      key: String(f.key || "").trim(),
      label_en: String(f.label_en || "").trim(),
      label_hi: String(f.label_hi || "").trim(),
      type: f.type,
      required: Boolean(f.required),
      spoken_aliases: splitWords(f.spokenAliasesText),
    };
    if (f.type === "number") {
      out.unit = String(f.unit || "").trim().slice(0, 20);
      out.unit_hi = String(f.unit_hi || "").trim().slice(0, 20);
      out.integer = Boolean(f.integer);
      const min = parseOptionalNumber(f.min);
      const max = parseOptionalNumber(f.max);
      if (min !== null && Number.isFinite(min)) out.min = min;
      if (max !== null && Number.isFinite(max)) out.max = max;
      if (f.witness) {
        out.witness = "dial";
        out.integer = true;
        const tol = parseOptionalNumber(f.tolerance);
        if (tol !== null && Number.isFinite(tol) && tol >= 0) out.tolerance = tol;
        if (String(f.dial_hint || "").trim()) out.dial_hint = String(f.dial_hint).trim().slice(0, 600);
      }
      const units = splitWords(f.spokenUnitsText);
      if (units.length) out.spoken_units = units;
    } else if (f.type === "choice") {
      if (f.choices_from === "station_machines") {
        out.choices_from = "station_machines";
      } else {
        out.choices = parseChoicesText(f.choicesText, f.choicesRaw);
      }
    }
    return out;
  });

  const rules = [];
  const usedRuleIds = new Set();
  const uniqueRuleId = (base) => {
    const clean = slugify(base, "rule");
    if (!usedRuleIds.has(clean)) {
      usedRuleIds.add(clean);
      return clean;
    }
    for (let i = 2; i < 100; i++) {
      const candidate = `${clean.slice(0, 36)}_${i}`;
      if (!usedRuleIds.has(candidate)) {
        usedRuleIds.add(candidate);
        return candidate;
      }
    }
    return clean;
  };

  for (const f of draft.fields || []) {
    const key = String(f.key || "").trim();
    if (!key) continue;
    if (f.type === "number") {
      const rMin = parseOptionalNumber(f.ruleMin);
      const rMax = parseOptionalNumber(f.ruleMax);
      const hasMin = rMin !== null && Number.isFinite(rMin);
      const hasMax = rMax !== null && Number.isFinite(rMax);
      if (hasMin || hasMax) {
        let op = "outside";
        if (hasMin && !hasMax) op = f.ruleOp === "below" ? "below" : "outside";
        else if (!hasMin && hasMax) op = f.ruleOp === "above" ? "above" : "outside";
        const msgEn = String(f.ruleMessageEn || "").trim()
          || (hasMin && hasMax
            ? `${f.label_en || key} is outside ${rMin}-${rMax}${f.unit ? ` ${f.unit}` : ""}`
            : hasMax
              ? `${f.label_en || key} is above ${rMax}${f.unit ? ` ${f.unit}` : ""}`
              : `${f.label_en || key} is below ${rMin}${f.unit ? ` ${f.unit}` : ""}`);
        const msgHi = String(f.ruleMessageHi || "").trim()
          || (hasMin && hasMax
            ? `${f.label_hi || f.label_en || key} ${rMin}-${rMax} सीमा से बाहर है`
            : "सीमा से बाहर है");
        rules.push({
          id: uniqueRuleId(`${key}_limit`),
          field: key,
          op,
          ...(hasMin ? { min: rMin } : {}),
          ...(hasMax ? { max: rMax } : {}),
          action: f.ruleAction === "flag" ? "flag" : "needs_review",
          message_en: msgEn.slice(0, 80),
          message_hi: msgHi.slice(0, 80),
        });
      }
    } else if (f.type === "yes_no" && (f.ruleWhenBool === "true" || f.ruleWhenBool === "false")) {
      const boolVal = f.ruleWhenBool === "true";
      rules.push({
        id: uniqueRuleId(`${key}_review`),
        field: key,
        op: "is",
        value: boolVal,
        action: f.ruleAction === "flag" ? "flag" : "needs_review",
        message_en: (String(f.ruleMessageEn || "").trim() || `${f.label_en || key} needs supervisor review`).slice(0, 80),
        message_hi: (String(f.ruleMessageHi || "").trim() || `${f.label_hi || f.label_en || key} — सुपरवाइज़र जाँच`).slice(0, 80),
      });
    }
  }

  const fieldKeys = new Set(fields.map((f) => f.key));
  for (const r of draft.extraRules || []) {
    if (fieldKeys.has(r.field)) {
      rules.push({ ...r, id: uniqueRuleId(r.id) });
    }
  }

  return {
    id: String(draft.id || "").trim(),
    name_en: String(draft.name_en || "").trim(),
    name_hi: String(draft.name_hi || "").trim(),
    fields,
    rules,
    confirm_required: true,
  };
}

export function toPreviewStationData(draft) {
  const payload = toTemplatePayload(draft);
  const previewFields = payload.fields.map((f) => {
    if (f.type === "choice" && f.choices_from === "station_machines") {
      return {
        ...f,
        choices: [
          { value: "Machine 1", label_en: "Machine 1", label_hi: "मशीन 1" },
          { value: "Machine 2", label_en: "Machine 2", label_hi: "मशीन 2" },
        ],
      };
    }
    return f;
  });
  return {
    station: { id: "preview" },
    register: {
      id: payload.id || "preview",
      version: draft.version || 1,
      fields: previewFields,
    },
  };
}
