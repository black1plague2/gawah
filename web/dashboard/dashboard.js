const $ = id => document.getElementById(id);
const money = n => `₹ ${Number(n).toLocaleString("en-IN", {maximumFractionDigits: 2})}`;
const node = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
const get = async url => { const r = await fetch(url, {cache: "no-store"}); if (!r.ok) throw Error(`HTTP ${r.status}`); return r.json(); };
const shortHash = h => h ? `${h.slice(0, 4)}…${h.slice(-4)}` : "—";
const photo = row => {
  if (!row.photo_url || !row.photo_url.startsWith("/" ) || row.photo_url.startsWith("//")) return null;
  const img = node("img", null, "photo"); img.src = row.photo_url; img.alt = `Dial photo for batch ${row.batch_no}`; return img;
};
const embedded = new URLSearchParams(location.search).get("embed") === "1";
if (embedded) document.body.classList.add("embed");
let showAll = false;
let currentRows = [];
const hot = (id, n) => $(id).closest(".kpi")?.classList.toggle("is-hot", n > 0);
function openDialog(id, trigger) {
  const dialog = $(id); dialog._trigger = trigger; dialog.showModal();
}
for (const trigger of document.querySelectorAll("[data-open]")) trigger.addEventListener("click", () => openDialog(trigger.dataset.open, trigger));
for (const dialog of document.querySelectorAll("dialog")) {
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => dialog._trigger?.focus());
}
function showPhoto(row, trigger) {
  const detail = $("photo-detail"); detail.replaceChildren();
  const img = photo(row); if (img) detail.append(img);
  detail.append(node("p", `Dial ${row.witness_reading ?? "\u2014"} \u00b0C; worker said ${row.temperature_c} \u00b0C`));
  openDialog("photo-dialog", trigger);
}
const hhmm = iso => new Date(iso).toLocaleTimeString("en-GB", {hour: "2-digit", minute: "2-digit"});
const groups8 = h => h.match(/.{1,8}/g).join(" ");
const dialStates = {match: ["Dial matches", "dial--ok"], mismatch: ["Dial differs", "dial--bad"], unreadable: ["Dial unreadable", "dial--warn"]};
function recordStatus(row) {
  if (row.review) return ["Reviewed", "chip chip--seal"];
  if (row.needs_review) return ["Needs review", "chip chip--warn"];
  if (row.temp_out_of_limit || row.rejects_over_limit) return ["▲ Out of limit", "chip chip--danger"];
  return row.seal_hash ? ["Sealed", "chip chip--seal"] : ["Unsealed", "chip"];
}
function recordField(label, value, cls) {
  const box = node("div", null, `rec-field ${cls || ""}`.trim());
  const dt = node("dt", label, "rec-label"), dd = node("dd"); dd.append(value instanceof Node ? value : document.createTextNode(String(value)));
  box.append(dt, dd); return box;
}
function showRecord(row, trigger) {
  const detail = $("record-detail"); detail.replaceChildren();
  const img = photo(row); if (img) detail.append(img);
  const [statusText, statusClass] = recordStatus(row);
  const head = node("div", null, "rec-head");
  const title = node("div"); title.append(node("p", `Batch ${row.batch_no} · ${row.machine}`, "rec-title"), node("p", row.created_at ? `${hhmm(row.created_at)} · ${row.station_name || ""}`.replace(/ · $/, "") : "", "rec-time muted"));
  head.append(title, node("span", statusText, statusClass)); detail.append(head);
  const list = node("dl", null, "rec-list");
  const values = node("div", null, "rec-values");
  const tempBad = !!row.temp_out_of_limit, rejBad = !!row.rejects_over_limit;
  values.append(
    recordField("Temperature", `${tempBad ? "▲ " : ""}${row.temperature_c} °C`, `rec-val num${tempBad ? " is-limit" : ""}`),
    recordField("Rejects", `${rejBad ? "▲ " : ""}${row.rejects}`, `rec-val num${rejBad ? " is-limit" : ""}`));
  list.append(values);
  const heard = node("blockquote", row.transcript || "No transcript (typed or seeded)", row.transcript ? "rec-heard" : "rec-heard muted");
  if (row.transcript) heard.lang = /[ऀ-ॿ]/.test(row.transcript) ? "hi" : "en";
  list.append(recordField("Heard", heard, "rec-well"));
  const [dialText, dialClass] = dialStates[row.witness_status] || ["No dial photo", "dial--none"];
  list.append(recordField("Dial", row.witness_reading != null ? `${dialText} · reading ${row.witness_reading} °C` : dialText, `rec-dial ${dialClass}`));
  const flags = [row.temp_out_of_limit && "Temperature out of limit", row.rejects_over_limit && "Rejects above limit", row.needs_review && "Needs review"].filter(Boolean);
  if (flags.length) { const f = node("span"); for (const t of flags) f.append(node("span", `▲ ${t}`, "chip chip--danger")); list.append(recordField("Flags", f, "rec-flags")); }
  list.append(recordField("Source", node("span", row.source, "chip"), "rec-source"));
  const seal = node("div", null, "rec-seal");
  if (row.seal_hash) {
    const code = node("code", groups8(row.seal_hash), "rec-hash"); code.title = row.seal_hash;
    const copy = node("button", "Copy", "btn btn--quiet rec-copy"); copy.type = "button"; copy.setAttribute("aria-label", "Copy seal hash");
    copy.addEventListener("click", async () => { try { await navigator.clipboard.writeText(row.seal_hash); copy.textContent = "Copied"; } catch { copy.textContent = "Select and copy"; } setTimeout(() => { copy.textContent = "Copy"; }, 2000); });
    seal.append(code, copy);
  } else seal.append(node("span", "Unsealed", "muted"));
  list.append(recordField("Seal", seal, "rec-well"));
  detail.append(list);
  if (row.audio_url && row.audio_url.startsWith("/") && !row.audio_url.startsWith("//")) { const audio = node("audio"); audio.controls = true; audio.preload = "none"; audio.src = row.audio_url; detail.append(audio); }
  openDialog("record-dialog", trigger);
}
const reviewerNames = new Map();
const reviewing = new Set();
let reviewVersion = 0;
const reviewDecision = review => ({accept_spoken: `Kept spoken ${review.temperature_c} °C`, accept_dial: `Used dial ${review.temperature_c} °C`, reject: "Rejected"})[review.decision];
function reviewItem(row) {
  const item = node("div", null, "rq");
  const img = photo(row);
  if (img) { const button = node("button", null, "photo-button"); button.type = "button"; button.setAttribute("aria-label", `View photo for batch ${row.batch_no}`); button.append(img); button.addEventListener("click", () => showPhoto(row, button)); item.append(button); } else item.classList.add("no-photo");
  const info = node("div");
  const rqHead = node("div", null, "rq-head"); rqHead.append(node("b", `Batch ${row.batch_no} · ${row.machine}`, "num"), node("span", row.review ? "Reviewed" : "Needs review", row.review ? "chip chip--seal" : "chip chip--warn"));
  info.append(rqHead, node("p", row.witness_status === "mismatch" ? `▲ Dial ${row.witness_reading ?? "—"} °C; worker said ${row.temperature_c} °C` : "Dial unreadable", "why"));
  item.append(info);
  if (row.review) {
    info.append(node("p", `${reviewDecision(row.review)} · ${row.review.reviewer}`), node("p", `Review seal ${shortHash(row.review.seal_hash)}`, "hash"));
  } else {
    const form = node("form", null, "inputs");
    const label = node("label", "Reviewer name");
    const input = node("input"); input.type = "text"; input.name = "reviewer"; input.required = true; input.maxLength = 60; input.autocomplete = "name"; input.value = reviewerNames.get(row.id) || "";
    input.addEventListener("input", () => reviewerNames.set(row.id, input.value));
    label.append(input); form.append(label);
    const choices = [["accept_spoken", `Keep spoken ${row.temperature_c} °C`]];
    if (row.witness_reading != null) choices.push(["accept_dial", `Use dial ${row.witness_reading} °C`]);
    choices.push(["reject", "Reject"]);
    for (const [decision, text] of choices) { const button = node("button", text, "btn btn--quiet"); button.type = "submit"; button.value = decision; button.name = "decision"; form.append(button); }
    const message = node("p", "", "muted"); message.setAttribute("role", "status");
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (reviewing.has(row.id)) return;
      if (!input.value.trim()) { input.setCustomValidity("Enter the reviewer's name."); input.reportValidity(); input.addEventListener("input", () => input.setCustomValidity(""), {once: true}); return; }
      const decision = event.submitter?.value;
      if (!decision) return;
      const buttons = [...form.querySelectorAll("button")];
      reviewing.add(row.id); buttons.forEach(button => button.disabled = true); input.disabled = true; message.textContent = "Sealing review…";
      try {
        const response = await fetch(`/api/rows/${row.id}/review`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({decision, reviewer: input.value.trim()})});
        if (!response.ok) {
          const detail = await response.json().catch(() => ({}));
          throw Error(detail.message || (response.status === 409 ? "This record has already been reviewed or no longer needs review. Reload to see its status." : "Could not save the review. Try again."));
        }
        const saved = await response.json();
        row.review = saved;
        reviewerNames.delete(row.id);
        reviewVersion += 1;
        renderRows(currentRows); lastRows = JSON.stringify(currentRows);
      } catch (error) { message.textContent = error.message || "Could not save the review. Check the connection and try again."; }
      finally { reviewing.delete(row.id); buttons.forEach(button => button.disabled = false); input.disabled = false; }
    });
    form.append(message);
    const actions = node("div", null, "acts"); actions.append(form); item.append(actions);
  }
  return item;
}
function renderRows(rows) {
  currentRows = rows;
  const body = $("log-body"); body.replaceChildren();
  const visible = rows.slice(0, embedded ? 5 : showAll ? rows.length : 10);
  for (const row of visible) {
    const tr = node("tr", null, row.review ? "" : row.needs_review ? "row--review" : row.temp_out_of_limit || row.rejects_over_limit ? "row--limit" : "");
    const add = (label, content, cls) => { const td = node("td", null, cls); td.dataset.l = label; td.append(content instanceof Node ? content : document.createTextNode(String(content))); tr.append(td); };
    add("Time", new Date(row.created_at).toLocaleTimeString("en-GB", {hour: "2-digit", minute: "2-digit"}), "tm");
    const stationCell = node("span", row.station_name || ""); if (row.station_id && row.station_id !== "oven-line") { stationCell.textContent = ""; stationCell.append(node("span", row.station_name || row.station_id, "chip chip--warn")); }
    add("Station", stationCell); add("Machine", row.machine, "n");
    const button = node("button", String(row.batch_no), "record-button"); button.type = "button"; button.setAttribute("aria-label", `View record for batch ${row.batch_no}`); button.addEventListener("click", () => showRecord(row, button));
    add("Batch", button); add("Temp", `${row.temp_out_of_limit ? "\u25b2 " : ""}${row.temperature_c} \u00b0C`, `n temp${row.temp_out_of_limit ? " is-limit" : ""}`); add("Rejects", row.rejects, "n"); add("Dial", photo(row) || "\u2014", photo(row) ? "" : "dial-empty");
    const status = node("div"); if (row.temp_out_of_limit) { const c = node("span", null, "chip chip--danger"); c.append(node("span", "▲ Temp out of limit", "chip-long"), node("span", "▲ Temp high", "chip-short")); c.title = "Temperature out of limit"; status.append(c); } if (row.rejects_over_limit) status.append(node("span", "▲ Rejects high", "chip chip--danger")); if (row.review) status.append(node("span", "Reviewed", "chip chip--seal")); else if (row.needs_review) status.append(node("span", "Needs review", "chip chip--warn")); if (!status.childNodes.length) status.append(node("span", row.seal_hash ? "Sealed" : "Unsealed", row.seal_hash ? "chip chip--seal" : "chip")); add("Status", status); add("Seal", shortHash(row.seal_hash), "hash"); body.append(tr);
  }
  $("log-state").textContent = rows.length ? `Showing ${visible.length} of ${rows.length} latest records` : "No batches logged yet";
  $("show-all").hidden = embedded || rows.length <= 10; $("show-all").textContent = showAll ? "Show latest 10 records" : "Show latest 200 records";
  const review = $("review"); review.replaceChildren(); const pending = rows.filter(r => r.needs_review); const open = pending.filter(r => !r.review).length; $("count-review").textContent = open; hot("count-review", open); $("review-section").classList.toggle("has-items", open > 0);
  if (!pending.length) review.append(node("p", "No records need review. A record is flagged for review when the dial photo and the spoken temperature differ by more than 5 °C, or the dial cannot be read.", "muted"));
  for (const row of (embedded ? pending.filter(r => !r.review).slice(0, 2) : pending)) review.append(reviewItem(row));
}
$("show-all").addEventListener("click", () => { showAll = !showAll; renderRows(currentRows); $("show-all").focus(); });
function renderStats(s) {
  const shift = s.shift; $("count-all").textContent = shift.batches; $("shift-batches").textContent = shift.batches;
  const temp = shift.out_of_limit.filter(x => x.field === "temperature_c").length, rej = shift.out_of_limit.filter(x => x.field === "rejects").length;
  $("count-temp").textContent = temp; hot("count-temp", temp);
  $("count-rejects").textContent = rej; hot("count-rejects", rej);
  $("shift-last").textContent = shift.last_log_at ? `Last log: ${new Date(shift.last_log_at).toLocaleTimeString("en-GB", {hour: "2-digit", minute: "2-digit"})}` : "No batches yet today";
  const spoken = [s.by_engine.browser, s.by_engine.live].filter(Boolean); const attempts = spoken.reduce((n, e) => n + e.attempts, 0); const first = spoken.reduce((n, e) => n + e.first_try, 0);
  $("first-try").textContent = attempts ? `First try: ${first} of ${attempts} (${Math.round(first * 100 / attempts)}%)` : "No spoken attempts yet today";
  $("first-try-by").textContent = Object.entries(s.by_engine).map(([engine, e]) => `${engine}: ${e.first_try} of ${e.attempts}`).join(" · ");
}
function chart(id, data, key, value, unit, empty) {
  const host = $(id); host.replaceChildren(); if (!data.length) { host.append(node("p", empty, "chart-empty")); return; }
  const graph = node("div"); graph.setAttribute("role", "img"); graph.setAttribute("aria-label", data.map(x => `${x[key].replaceAll("_", " ")}: ${x[value]} ${unit}`).join(", "));
  const wrap = node("div", null, "pareto"); const names = node("div", null, "names"); const ns = "http://www.w3.org/2000/svg"; const svg = document.createElementNS(ns, "svg"); svg.setAttribute("height", String(data.length * 44)); svg.setAttribute("aria-hidden", "true"); const max = Math.max(...data.map(x => x[value]), 1);
  data.forEach((x, i) => { names.append(node("span", x[key].replaceAll("_", " "))); const rect = document.createElementNS(ns, "rect"); rect.setAttribute("x", "0"); rect.setAttribute("y", String(i * 44 + 10)); rect.setAttribute("width", `${x[value] / max * 75}%`); rect.setAttribute("height", "24"); rect.setAttribute("class", i ? "bar" : "bar top"); svg.append(rect); const label = document.createElementNS(ns, "text"); label.setAttribute("x", `${x[value] / max * 75}%`); label.setAttribute("dx", "8"); label.setAttribute("y", String(i * 44 + 22)); label.setAttribute("class", "val"); label.textContent = x[value]; svg.append(label); }); wrap.append(names, svg); graph.append(wrap); host.append(graph);
}
let inputsReady = false;
let lastRows = "";
async function savings(params = "") {
  try { const s = await get(`/api/savings${params}`); $("sv-total").textContent = money(s.total_inr); $("sv-range").replaceChildren(document.createTextNode("Likely range "), node("b", `${money(s.low_inr)} – ${money(s.high_inr)}`)); const lines = $("sv-lines"); lines.replaceChildren(); for (const line of s.lines) { const div = node("div", null, "line"); div.append(node("dt", line.key, "ltr"), node("dd", line.label, "nm"), node("b", money(line.value_inr))); lines.append(div); } if (!inputsReady) { for (const input of $("sv-inputs").querySelectorAll("input")) input.value = s.lines[0].inputs[input.name]; inputsReady = true; } $("savings-status").textContent = `Estimate from observations on ${s.from_date} to ${s.to_date}; assumptions are editable.`; }
  catch { $("savings-status").textContent = "Could not update estimate. Check the inputs and try again."; }
}
$("sv-inputs").addEventListener("submit", event => { event.preventDefault(); savings(`?${new URLSearchParams(new FormData(event.currentTarget))}`); });
let ticks = 0;
let lastSeal = null;
async function poll() {
  if (document.hidden) { setTimeout(poll, 2000); return; } // a background tab costs the server nothing
  const version = reviewVersion;
  const checkSeal = ticks++ % 5 === 0; // the chain check hashes every record, so it runs every 10 s, not every 2 s
  const [rows, stats, pareto, sealNow] = await Promise.allSettled([get("/api/rows?limit=200"), get("/api/stats"), get("/api/pareto"), checkSeal ? get("/api/seal/verify") : Promise.resolve(null)]);
  const seal = checkSeal ? (lastSeal = sealNow) : lastSeal;
  $("offline").hidden = rows.status === "fulfilled"; if (rows.status === "fulfilled") { const snapshot = JSON.stringify(rows.value.rows); if (version === reviewVersion && snapshot !== lastRows && !reviewing.size && !$("review").contains(document.activeElement)) { renderRows(rows.value.rows); lastRows = snapshot; } } if (stats.status === "fulfilled") renderStats(stats.value);
  if (pareto.status === "fulfilled") { chart("pareto-rejects", pareto.value.rejects_by_machine, "machine", "rejects", "rejects", "No rejects logged yet today."); chart("pareto-downtime", pareto.value.downtime_by_reason, "reason_code", "minutes", "minutes", "No downtime logged yet. Say 'Machine band' on the operator screen."); }
  else { $("pareto-rejects").textContent = "Could not load reject totals."; $("pareto-downtime").textContent = "Could not load downtime totals."; }
  const chip = $("seal-chip"); if (!seal) { /* first check still pending */ } else if (seal.status === "fulfilled") { const v = seal.value; chip.className = `chip ${v.ok ? "chip--seal" : "chip--danger"}`; const role = v.ok ? "status" : "alert"; if (chip.getAttribute("role") !== role) chip.setAttribute("role", role); const label = v.ok ? `Chain intact · ${v.checked} records` : `Chain broken at ${v.broken_kind || "record"} ${v.broken_at}`; if (chip.textContent !== label) chip.textContent = label; } else { chip.className = "chip"; chip.setAttribute("role", "status"); chip.textContent = "Seal check unavailable"; }
  setTimeout(poll, 2000);
}
savings(); poll();
