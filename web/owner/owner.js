// Owner dashboard frontend: loads /api/owner/summary and shows it in ONE language at a time (GawahLang, /shared/lang.js).
// Everything on screen is rebuilt from the last summary when the language changes.
const L = window.GawahLang;
const $ = id => document.getElementById(id);
const node = (tag, text, cls) => {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
};
const p = (en, hi) => L.pick(en, hi);

let summaryLang = "en";
let summaryLines = [];
let summaryBusy = false;
let lastData = null;
let me = null;
let registersById = new Map();
let statusKey = "ready";

const NO_DATA = () => p("no data yet", "अभी कोई जानकारी नहीं");

async function fetchJson(url, options) {
  const res = await fetch(url, { cache: "no-store", ...options });
  if (res.status === 401) { location.href = "/signin"; throw new Error("Please sign in"); }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.message || `HTTP ${res.status}`);
  }
  return res.json();
}

function safePhotoUrl(url) {
  return typeof url === "string" && url.startsWith("/photos/") && !url.startsWith("//") ? url : null;
}

/* ---- field labels instead of raw keys (#6) ----
   The server writes an entry summary as "batch_no: 113 · defect_type: none". We turn each "key: value" into
   "Batch number: 113" using the register's own field and choice labels, in the language on screen. */
const REASONS = {
  temp_out_of_limit: ["Temperature out of limit", "तापमान सीमा से बाहर"],
  rejects_over_limit: ["Rejects over limit", "रिजेक्ट सीमा से ज़्यादा"],
  dial_mismatch: ["Dial does not match", "डायल मेल नहीं खाता"],
  dial_unreadable: ["Dial photo unreadable", "डायल फ़ोटो पढ़ी नहीं गई"],
  needs_review: ["Needs review", "जाँच चाहिए"],
};

function prettyKey(key) {
  const words = String(key).replaceAll("_", " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function fieldFor(item, key) {
  const reg = registersById.get(item.register_id);
  return reg ? (reg.fields || []).find(f => f.key === key) : null;
}

function labelOf(obj, fallback) {
  const hi = obj && obj.label_hi, en = obj && obj.label_en;
  return L.get() === "hi" ? (hi || en || fallback) : (en || fallback);
}

function valueText(item, key, raw) {
  const f = fieldFor(item, key);
  if (raw === "yes") return p("Yes", "हाँ");
  if (raw === "no") return p("No", "नहीं");
  if (f && f.type === "choice") {
    const c = (f.choices || []).find(x => String(x.value) === raw);
    if (c) return labelOf(c, raw);
  }
  if (f && f.unit && /^-?\d+(\.\d+)?$/.test(raw)) return `${raw} ${L.get() === "hi" && f.unit_hi ? f.unit_hi : f.unit}`;
  return raw;
}

function friendlySummary(item) {
  const text = String(item.summary || "");
  return text.split(" · ").map(part => {
    const m = /^([a-z][a-z0-9_-]*): ([\s\S]*)$/i.exec(part);
    if (!m) return part;
    const f = fieldFor(item, m[1]);
    return `${f ? labelOf(f, prettyKey(m[1])) : prettyKey(m[1])}: ${valueText(item, m[1], m[2])}`;
  }).join(" · ");
}

/* a summary paragraph where any word with a hyphen (like M-12) is kept in one piece instead of breaking after the hyphen */
function summaryPara(item) {
  const para = node("p", null, "muted");
  for (const part of friendlySummary(item).split(/(\S*-\S*)/)) {
    if (!part) continue;
    if (part.includes("-")) para.append(node("span", part, "nb"));
    else para.append(document.createTextNode(part));
  }
  return para;
}

/* #13: a machine that carries the station's own name is shown once. */
function whereLabel(item) {
  return item.machine && item.machine !== item.station_name ? `${item.machine} · ${item.station_name}` : (item.station_name || item.machine);
}

function reasonText(code) {
  const r = REASONS[code];
  return r ? p(r[0], r[1]) : prettyKey(code);
}

/* ---- cards ---- */
/* a tile can say "ok" (green dot) or "warn" (orange dot + warm tile) next to its status line; null clears it */
function setKpiState(tile, state) {
  tile.classList.toggle("kpi--ok", state === "ok");
  tile.classList.toggle("kpi--warn", state === "warn");
}

function renderCards(data) {
  const rec = $("kpi-records-today");
  if (data.records_today == null) {
    rec.textContent = NO_DATA();
    $("kpi-records-sub").textContent = p("Entries and rows today", "आज की एंट्री और पंक्तियाँ");
  } else {
    rec.textContent = String(data.records_today);
    $("kpi-records-sub").textContent = p(`Logged on ${data.date}`, `${data.date} को दर्ज`);
  }

  const rejEl = $("kpi-rejection-rate");
  setKpiState($("kpi-rejection-tile"), null);
  if (!data.rejection_rate) {
    rejEl.textContent = NO_DATA();
    $("kpi-rejection-sub").textContent = p("Against your target", "आपके लक्ष्य के मुक़ाबले");
  } else {
    const rr = data.rejection_rate;
    rejEl.textContent = `${rr.pct}%`;
    const target = rr.target_max != null ? p(`target ≤ ${rr.target_max}`, `लक्ष्य ≤ ${rr.target_max}`) : p("no target set", "लक्ष्य तय नहीं");
    $("kpi-rejection-sub").textContent = p(`${rr.over_target_count} of ${rr.records} over limit · ${target}`, `${rr.records} में से ${rr.over_target_count} सीमा से ऊपर · ${target}`);
    if (rr.target_max != null) setKpiState($("kpi-rejection-tile"), Number(rr.pct) <= Number(rr.target_max) ? "ok" : "warn");
  }

  const downEl = $("kpi-downtime");
  if (data.downtime_minutes == null) {
    downEl.textContent = NO_DATA();
    $("kpi-downtime-sub").textContent = p("Minutes logged today", "आज दर्ज मिनट");
  } else {
    downEl.textContent = p(`${data.downtime_minutes} min`, `${data.downtime_minutes} मिनट`);
    $("kpi-downtime-sub").textContent = p("Recorded today", "आज दर्ज");
  }

  const pendEl = $("kpi-pending-reviews");
  const tile = $("kpi-pending-tile");
  if (data.pending_reviews == null) {
    pendEl.textContent = NO_DATA();
    setKpiState(tile, null);
    $("kpi-pending-sub").textContent = p("Waiting for a supervisor", "सुपरवाइज़र की जाँच बाकी");
  } else {
    pendEl.textContent = String(data.pending_reviews);
    setKpiState(tile, data.pending_reviews > 0 ? "warn" : "ok");
    $("kpi-pending-sub").textContent = data.pending_reviews > 0 ? p("Tap to review", "जाँचने के लिए दबाएँ") : p("All caught up", "सब जाँचा जा चुका");
  }

  const accEl = $("kpi-accuracy");
  const acc = data.accuracy;
  const accBar = $("kpi-accuracy-bar");
  accBar.hidden = true;
  if (!acc || !acc.has_data || acc.first_try_accuracy == null) {
    accEl.textContent = NO_DATA();
    $("kpi-accuracy-sub").textContent = p("Open accuracy page →", "सटीकता पेज खोलें →");
  } else {
    accEl.textContent = `${(Number(acc.first_try_accuracy) * 100).toFixed(1)}%`;
    accBar.value = Math.round(Number(acc.first_try_accuracy) * 100);
    accBar.hidden = false;
    $("kpi-accuracy-sub").textContent = p(`${acc.first_try_count} of ${acc.total_attempts} right the first time →`, `${acc.total_attempts} में से ${acc.first_try_count} पहली बार सही →`);
  }
  for (const v of document.querySelectorAll(".kpi-val")) v.classList.toggle("is-empty", v.textContent === NO_DATA());
}

function renderMachines(machines) {
  const host = $("by-machine-list");
  host.replaceChildren();
  $("machine-count").textContent = machines && machines.length ? p(`${machines.length} machines`, `${machines.length} मशीनें`) : "";
  if (!machines || !machines.length) {
    host.append(node("p", NO_DATA(), "empty-note"));
    return;
  }
  const maxWeek = Math.max(...machines.map(m => m.week), 1);
  const wrap = node("div", null, "machine-bars");
  for (const m of machines) {
    const row = node("div", null, "machine-row");
    const head = node("div", null, "machine-row-head");
    const active = m.today > 0;
    head.append(
      node("span", m.label, "machine-name"),
      node("span", active ? p("Logging today", "आज दर्ज हो रहा") : p("Idle today", "आज कोई एंट्री नहीं"), active ? "pill pill--ok" : "pill pill--idle"),
      node("span", p(`Today ${m.today} · Week ${m.week}`, `आज ${m.today} · हफ़्ता ${m.week}`), "machine-counts"),
    );
    const pair = node("div", null, "bar-pair");
    const addBar = (label, value, cls) => {
      const item = node("div", null, "bar-item");
      item.append(node("span", label, "bar-lbl"));
      const prog = document.createElement("progress");
      prog.className = `bar-progress ${cls || ""}`.trim();
      prog.max = maxWeek;
      prog.value = value;
      prog.setAttribute("aria-label", `${m.label} ${label}: ${value}`);
      item.append(prog, node("span", String(value), "bar-num"));
      pair.append(item);
    };
    addBar(p("Today", "आज"), m.today, "");
    addBar(p("Week", "हफ़्ता"), m.week, "bar-progress--week");
    row.append(head, pair);
    wrap.append(row);
  }
  host.append(wrap);
}

function photoLinks(item, photo, linkText) {
  const links = node("div", null, "att-links");
  const img = node("img", null, "dial-thumb");
  img.src = photo;
  img.alt = p(`Dial photo for ${item.register_label}`, `${item.register_label} की डायल फ़ोटो`);
  const photoLink = node("a", linkText);
  photoLink.href = photo;
  photoLink.target = "_blank";
  photoLink.rel = "noopener";
  links.append(img, photoLink);
  return links;
}

function renderAttention(items, hasData) {
  const host = $("attention-list");
  host.replaceChildren();
  $("attention-count").textContent = items && items.length ? p(`${items.length} to look at`, `${items.length} देखने हैं`) : "";
  if (!items || !items.length) {
    host.append(node("p", hasData ? p("Nothing out of limit today.", "आज कुछ भी सीमा से बाहर नहीं।") : NO_DATA(), "empty-note"));
    return;
  }
  const list = node("div", null, "att-list");
  for (const item of items) {
    const card = node("div", null, "att-item");
    const head = node("div", null, "att-head");
    head.append(node("strong", whereLabel(item)), node("span", item.register_label, "muted"));
    const chips = node("div", null, "att-chips");
    for (const r of item.reasons || []) chips.append(node("span", reasonText(r), "pill pill--review"));
    if (item.reviewed) chips.append(node("span", p("Reviewed", "जाँचा गया"), "pill pill--saved"));
    const links = node("div", null, "att-links");
    const entryLink = node("a", p("View entry →", "एंट्री देखें →"));
    entryLink.href = item.entry_url || "/audit";
    links.append(entryLink);
    card.append(head, chips, summaryPara(item), links);
    const photo = safePhotoUrl(item.photo_url);
    if (photo) card.append(photoLinks(item, photo, p("Open dial photo →", "डायल फ़ोटो खोलें →")));
    list.append(card);
  }
  host.append(list);
}

/* #7: with sign-in on, the server records the signed-in person, so the name box is not shown and not required. */
const nameFromLogin = () => Boolean(me && me.authenticated && me.user);

function renderReviewQueue(queue, hasData) {
  const host = $("owner-review-list");
  host.replaceChildren();
  host.classList.toggle("panel--review", Boolean(queue && queue.length)); // warm only when something is waiting
  $("review-count").textContent = queue && queue.length ? p(queue.length === 1 ? "1 entry" : `${queue.length} entries`, `${queue.length} एंट्री`) : "";
  if (!queue || !queue.length) {
    host.append(node("p", hasData ? p("Nothing is waiting for review.", "जाँच के लिए कुछ बाकी नहीं।") : NO_DATA(), "empty-note"));
    return;
  }
  const wrap = node("div", null, "rev-list");
  for (const item of queue) {
    const row = node("div", null, "rev-item");
    const head = node("div", null, "rev-head");
    head.append(
      node("strong", `${item.register_label} · ${whereLabel(item)}`),
      node("span", p("Needs review", "जाँच चाहिए"), "pill pill--review"),
    );
    row.append(head, summaryPara(item));

    const photo = safePhotoUrl(item.photo_url);
    if (photo) row.append(photoLinks(item, photo, p("Open dial photo →", "डायल फ़ोटो खोलें →")));

    const form = node("form", null, "rev-form");
    let input = null;
    if (!nameFromLogin()) {
      const label = node("label", p("Reviewer name", "जाँचने वाले का नाम"));
      input = document.createElement("input");
      input.type = "text";
      input.name = "reviewer";
      input.required = true;
      input.maxLength = 60;
      input.placeholder = p("e.g. Sunita", "जैसे सुनीता");
      label.append(input);
      form.append(label);
    }

    const acts = node("div", null, "rev-actions");
    const choices = item.has_dial
      ? [
          ["accept_spoken", item.spoken_value != null ? p(`Keep spoken (${item.spoken_value})`, `बोला हुआ रखें (${item.spoken_value})`) : p("Keep spoken", "बोला हुआ रखें"), true],
          ...(item.dial_reading != null ? [["accept_dial", p(`Use dial (${item.dial_reading})`, `डायल वाला लें (${item.dial_reading})`), false]] : []),
          ["reject", p("Reject", "अस्वीकार"), false],
        ]
      : [
          ["approve", p("Approve", "मंज़ूर करें"), true],
          ["reject", p("Reject", "अस्वीकार"), false],
        ];
    for (const [decision, text, primary] of choices) {
      const btn = node("button", text, primary ? "btn btn--primary" : "btn");
      btn.type = "submit";
      btn.name = "decision";
      btn.value = decision;
      acts.append(btn);
    }

    const msg = node("p", "", "muted");
    msg.setAttribute("role", "status");

    form.addEventListener("submit", async event => {
      event.preventDefault();
      const reviewer = input ? input.value.trim() : "";
      if (input && !reviewer) { input.reportValidity(); return; }
      const decision = event.submitter?.value;
      if (!decision) return;
      const buttons = [...form.querySelectorAll("button")];
      buttons.forEach(b => { b.disabled = true; });
      if (input) input.disabled = true;
      msg.textContent = p("Saving…", "सेव हो रहा है…");
      try {
        const endpoint = item.kind === "row" ? `/api/rows/${item.id}/review` : `/api/entries/${item.id}/review`;
        await fetchJson(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            decision,
            ...(input ? { reviewer } : {}),
            ...(item.field_key ? { field_key: item.field_key } : {}),
          }),
        });
        await loadOwnerDashboard();
      } catch (err) {
        msg.textContent = err.message || p("Could not save the review.", "जाँच सेव नहीं हो सकी।");
        buttons.forEach(b => { b.disabled = false; });
        if (input) input.disabled = false;
      }
    });

    form.append(acts, msg);
    row.append(form);
    wrap.append(row);
  }
  host.append(wrap);
}

function fillSelect(sel, allText, rows) {
  if (!sel) return;
  const prev = sel.value;
  sel.replaceChildren();
  const all = document.createElement("option");
  all.value = "";
  all.textContent = allText;
  sel.append(all);
  for (const [value, text] of rows) {
    const opt = document.createElement("option");
    opt.value = value;
    opt.textContent = text;
    sel.append(opt);
  }
  if (prev && [...sel.options].some(o => o.value === prev)) sel.value = prev;
}

function syncHandoverSelectors(data) {
  const hi = L.get() === "hi";
  fillSelect($("handover-station"), p("All stations", "सभी स्टेशन"),
    (data.stations || []).map(s => [s.id, hi ? (s.name_hi || s.name) : s.name]));
  fillSelect($("handover-register"), p("All registers", "सभी रजिस्टर"),
    (data.registers || []).map(r => [r.id, `${hi ? (r.name_hi || r.name_en) : r.name_en} v${r.version}`]));
}

const STATUS = {
  ready: () => p("Five short lines from today's records. Nothing is sent automatically.", "आज के रिकॉर्ड से पाँच छोटी पंक्तियाँ। कुछ भी अपने आप नहीं भेजा जाता।"),
  writing: () => p("Writing the summary…", "सारांश लिख रहे हैं…"),
  done: () => p("Summary ready. Not sent anywhere.", "सारांश तैयार है। कहीं नहीं भेजा गया।"),
  copied: () => p("Copied.", "कॉपी हो गया।"),
  copyfail: () => p("Could not copy. Select the lines above.", "कॉपी नहीं हुआ। ऊपर की पंक्तियाँ चुनकर कॉपी करें।"),
};
let statusText = null;
function setStatus(key, raw) {
  statusKey = key;
  statusText = raw || null;
  $("daily-summary-status").textContent = raw || STATUS[key]();
}

let handoverDefault = "";
function refreshHandoverDefault() {
  const el = $("handover-status");
  const next = p("Five lines for the next supervisor, from today's records.", "अगले सुपरवाइज़र के लिए आज के रिकॉर्ड से पाँच पंक्तियाँ।");
  if (!el.textContent || el.textContent === handoverDefault) el.textContent = next;
  handoverDefault = next;
}

function renderAll() {
  if (lastData) {
    renderCards(lastData);
    renderMachines(lastData.by_machine);
    renderAttention(lastData.needs_attention, lastData.has_data);
    renderReviewQueue(lastData.review_queue, lastData.has_data);
    syncHandoverSelectors(lastData);
    $("owner-status").textContent = p(`Updated · ${lastData.date}`, `अपडेट · ${lastData.date}`);
  }
  if (!statusText) setStatus(statusKey);
  refreshHandoverDefault();
}

async function loadOwnerDashboard() {
  $("owner-error").hidden = true;
  try {
    const [who, data, regs] = await Promise.all([
      fetchJson("/api/auth/me").catch(() => null),
      fetchJson("/api/owner/summary"),
      fetchJson("/api/registers").catch(() => ({ registers: [] })),
    ]);
    me = who;
    registersById = new Map((regs.registers || []).map(r => [r.id, r]));
    $("factory-label").textContent = me?.factory?.name || "";
    lastData = data;
    $("owner-status").className = "pill pill--saved";
    renderAll();
  } catch (err) {
    $("owner-status").className = "pill pill--bad";
    $("owner-status").textContent = p("Error", "त्रुटि");
    $("owner-error").textContent = err.message || p("Could not load the dashboard.", "डैशबोर्ड लोड नहीं हो सका।");
    $("owner-error").hidden = false;
  }
}

// ---- Daily Owner Summary ----
const summaryLangBtns = Array.from(document.querySelectorAll("[data-summary-lang]"));
function syncSummaryButtons() {
  for (const b of summaryLangBtns) b.setAttribute("aria-pressed", String(b.dataset.summaryLang === summaryLang));
}
for (const btn of summaryLangBtns) {
  btn.addEventListener("click", () => {
    summaryLang = btn.dataset.summaryLang;
    syncSummaryButtons();
    summaryLines = [];
    $("daily-summary-result").hidden = true;
    $("daily-summary-lines").replaceChildren();
    $("daily-summary-source").textContent = "";
  });
}

$("daily-summary-btn").addEventListener("click", async () => {
  if (summaryBusy) return;
  summaryBusy = true;
  $("daily-summary-btn").disabled = true;
  $("daily-summary-result").hidden = true;
  $("daily-summary-lines").replaceChildren();
  setStatus("writing");
  try {
    const res = await fetchJson("/api/owner/daily-summary", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lang: summaryLang }),
    });
    summaryLines = res.lines || [];
    for (const line of summaryLines) $("daily-summary-lines").append(node("li", line));
    $("daily-summary-source").textContent = res.source === "model"
      ? p("Numbers checked against today's records (written by the model).", "आँकड़े आज के रिकॉर्ड से जाँचे गए (मॉडल ने लिखा)।")
      : p("Built directly from today's records.", "सीधे आज के रिकॉर्ड से बना।");
    $("daily-summary-result").hidden = false;
    setStatus("done");
  } catch (err) {
    setStatus("ready", err.message || p("Could not write the summary.", "सारांश नहीं लिखा जा सका।"));
  } finally {
    summaryBusy = false;
    $("daily-summary-btn").disabled = false;
  }
});

$("daily-summary-copy").addEventListener("click", async () => {
  if (!summaryLines.length) return;
  try {
    await navigator.clipboard.writeText(summaryLines.join("\n"));
    setStatus("copied");
  } catch {
    setStatus("copyfail");
  }
});

$("refresh-owner").addEventListener("click", loadOwnerDashboard);

L.onChange(() => renderAll());
syncSummaryButtons();
loadOwnerDashboard();
