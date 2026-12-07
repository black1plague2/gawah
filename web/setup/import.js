const L = window.GawahLang;
const p = (en, hi) => L.pick(en, hi);

const $ = (id) => document.getElementById(id);
const msgEl = $("imp-msg");
const fileIn = $("pack-file");
const textIn = $("pack-text");
const planCard = $("imp-plan");
const errorsEl = $("imp-errors");
const warningsEl = $("imp-warnings");
const planList = $("imp-plan-list");
const applyBtn = $("apply-btn");
const sheet = $("imp-sheet");
const sheetRows = $("imp-sheet-rows");

let report = null; // the last preview or apply answer
let lastText = ""; // the pack text that was previewed: Apply sends exactly this
let credentials = []; // only ever held in memory, only until the sheet is removed

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (v !== false && v != null) node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null) node.append(c);
  return node;
}

function showMsg(kind, en, hi) {
  msgEl.dataset.kind = kind;
  msgEl.textContent = en ? p(en, hi) : "";
  msgEl.hidden = !en;
}

function planLines(plan) {
  const lines = [];
  const f = plan.factory;
  if (f && f.action === "rename") lines.push({ action: "update", en: `Factory name becomes "${f.name}".`, hi: `कारखाने का नाम "${f.name}" होगा।` });
  for (const r of plan.registers || []) {
    const label = `${r.id} (${r.name_en})`;
    if (r.action === "create") lines.push({ action: "create", en: `New register ${label}.`, hi: `नया रजिस्टर ${label}।` });
    else if (r.action === "update") lines.push({ action: "update", en: `Register ${label} changes: new version ${r.version}.`, hi: `रजिस्टर ${label} बदलेगा: नया संस्करण ${r.version}।` });
    else lines.push({ action: "same", en: `Register ${label} is already as in the pack.`, hi: `रजिस्टर ${label} पहले से पैक जैसा है।` });
  }
  for (const s of plan.stations || []) {
    if (s.action === "create") lines.push({ action: "create", en: `New station ${s.name} (${s.id}).`, hi: `नया स्टेशन ${s.name} (${s.id})।` });
    else if (s.action === "kept") lines.push({ action: "same", en: `Station ${s.name} exists with other details and stays as it is.`, hi: `स्टेशन ${s.name} अलग जानकारी के साथ है और वैसा ही रहेगा।` });
    else lines.push({ action: "same", en: `Station ${s.name} already exists.`, hi: `स्टेशन ${s.name} पहले से है।` });
  }
  for (const w of plan.people || []) {
    const roleHi = w.role === "worker" ? "कर्मचारी" : "सुपरवाइज़र";
    if (w.action === "create") lines.push({ action: "create", en: `New ${w.role}: ${w.name} (a PIN or password is made for the sheet).`, hi: `नया ${roleHi}: ${w.name} (शीट के लिए PIN या पासवर्ड बनेगा)।` });
    else if (w.action === "skipped") lines.push({ action: "same", en: `${w.name} (${w.role}) is skipped: see the note above.`, hi: `${w.name} (${roleHi}) छोड़ा गया: ऊपर का नोट देखें।` });
    else lines.push({ action: "same", en: `${w.name} (${w.role}) already exists.`, hi: `${w.name} (${roleHi}) पहले से है।` });
  }
  const v = plan.vocabulary;
  if (v && (v.new || v.existing)) {
    lines.push({ action: v.new ? "create" : "same", en: `Factory words: ${v.new} new, ${v.existing} already known.`, hi: `कारखाने के शब्द: ${v.new} नए, ${v.existing} पहले से।` });
  }
  for (const s of plan.settings || []) {
    const name = s.key === "audio_consent" ? ["audio recording consent", "ऑडियो रिकॉर्डिंग की सहमति"] : ["retention days", "रिकॉर्डिंग रखने के दिन"];
    if (s.action !== "kept") lines.push({ action: "update", en: `Setting changes: ${name[0]}.`, hi: `सेटिंग बदलेगी: ${name[1]}।` });
  }
  return lines;
}

function issueNode(issue, kind) {
  return el("p", { class: "imp-issue", "data-kind": kind },
    p(issue.message_en, issue.message_hi),
    el("code", {}, issue.path));
}

function render() {
  planCard.hidden = !report;
  if (!report) return;
  errorsEl.replaceChildren(...(report.errors || []).map((e) => issueNode(e, "error")));
  errorsEl.hidden = !(report.errors || []).length;
  warningsEl.replaceChildren(...(report.warnings || []).map((w) => issueNode(w, "warning")));
  planList.replaceChildren(...planLines(report.plan || {}).map((l) => el("li", { "data-action": l.action }, p(l.en, l.hi))));
  const nothing = report.ok && !planLines(report.plan || {}).some((l) => l.action !== "same");
  applyBtn.disabled = !report.ok || nothing;
}

function renderSheet() {
  sheetRows.replaceChildren(...credentials.map((c) => el("tr", {},
    el("th", { scope: "row" }, c.name + (c.email ? ` (${c.email})` : "")),
    el("td", {}, c.role === "worker" ? p("Worker", "कर्मचारी") : p("Supervisor", "सुपरवाइज़र")),
    el("td", { class: "pin" }, c.pin || c.password))));
  sheet.hidden = !credentials.length;
}

async function currentText() {
  const file = fileIn.files && fileIn.files[0];
  if (file) {
    if (file.size > 1000000) throw new Error("big");
    return file.text();
  }
  return textIn.value;
}

async function send(path, text) {
  const res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: text, credentials: "same-origin" });
  let data = {};
  try { data = await res.json(); } catch { /* not JSON */ }
  return { res, data };
}

// A refusal from the server (too big, not JSON, not allowed). A normal report with errors is shown in the plan instead.
function failure(res, data) {
  if (data && data.errors) return false;
  msgEl.dataset.kind = "error";
  msgEl.textContent = L.splitBi((data && data.message) || String(res.status));
  msgEl.hidden = false;
  return true;
}

$("preview-btn").addEventListener("click", async () => {
  showMsg("", "");
  let text;
  try { text = await currentText(); } catch { showMsg("error", "That file is over 1 MB.", "फ़ाइल 1 MB से बड़ी है।"); return; }
  if (!text.trim()) { showMsg("error", "Choose a file or paste a pack first.", "पहले फ़ाइल चुनें या पैक पेस्ट करें।"); return; }
  const { res, data } = await send("/api/factory-pack/preview", text);
  if (failure(res, data)) { report = null; render(); return; }
  lastText = text;
  report = data;
  render();
});

applyBtn.addEventListener("click", async () => {
  applyBtn.disabled = true;
  const { res, data } = await send("/api/factory-pack/apply", lastText);
  if (failure(res, data)) { applyBtn.disabled = false; return; }
  report = data;
  credentials = data.credentials || [];
  delete data.credentials;
  textIn.value = "";
  fileIn.value = "";
  lastText = "";
  render();
  applyBtn.disabled = true;
  renderSheet();
  if (data.ok) showMsg("ok", "Done. Everything in the pack is now set up.", "हो गया। पैक की सारी चीज़ें लागू हो गईं।");
});

$("print-btn").addEventListener("click", () => window.print());
$("clear-btn").addEventListener("click", () => {
  credentials = [];
  renderSheet();
});

L.onChange(() => { render(); renderSheet(); });
