// A daily production register; verification covers the global chain, not just this day.
const $ = (id) => document.getElementById(id);
const IST = "Asia/Kolkata";
const time = new Intl.DateTimeFormat("en-GB", { timeZone: IST, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const longDate = new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", day: "numeric", month: "long", year: "numeric" });
const todayIst = () => new Intl.DateTimeFormat("en-CA", { timeZone: IST }).format(new Date());

function cell(tr, text, cls = "") {
  const td = document.createElement("td");
  td.textContent = text;
  td.className = cls;
  tr.append(td);
}
function formatValues(values) {
  return Object.entries(values || {})
    .map(([k, v]) => `${k}: ${typeof v === "boolean" ? (v ? "yes" : "no") : v}`)
    .join(" · ") || "–";
}
function render(station, rows, entries = []) {
  const limits = station.limits;
  const entryStations = [...new Set(entries.map((e) => e.station_name || e.station_id).filter(Boolean))];
  $("station").textContent = rows.length ? station.name : (entryStations.join(", ") || station.name);
  const operators = [
    ...new Set([
      ...rows.map((row) => row.operator),
      ...entries.map((e) => e.worker_id),
    ].filter(Boolean)),
  ];
  $("operator").textContent = operators.join(", ") || station.operator || "–";
  $("n-all").textContent = rows.length + entries.length;
  const entryFlagged = entries.filter((e) => (e.flags || []).length > 0).length;
  $("n-temp").textContent = rows.filter((row) => row.temp_out_of_limit).length + entryFlagged;
  $("n-rejects").textContent = rows.filter((row) => row.rejects_over_limit).length;
  $("limits").textContent = rows.length || !entries.length
    ? `Limits: temperature ${limits.temperature_c.min} to ${limits.temperature_c.max} °C; at most ${limits.rejects.max} rejects a batch. Times in IST (UTC+05:30).`
    : "Showing sealed register entries for this day. Times in IST (UTC+05:30).";
  const body = $("rows");
  body.replaceChildren();
  rows.forEach((row, index) => {
    const tr = document.createElement("tr");
    tr.id = `row-${row.id}`;
    const flags = [];
    if (row.temp_out_of_limit) flags.push("▲ TEMP LIMIT");
    if (row.rejects_over_limit) flags.push("▲ REJECT LIMIT");
    if (row.review) flags.push("REVIEWED");
    else if (row.needs_review) flags.push("NEEDS REVIEW");
    if (flags.length) tr.dataset.flag = row.temp_out_of_limit || row.rejects_over_limit ? "limit" : row.review ? "reviewed" : "review";
    cell(tr, String(index + 1).padStart(2, "0"), "sn num");
    cell(tr, time.format(new Date(row.created_at)), "n");
    cell(tr, "Production log v1");
    cell(tr, row.machine, "n");
    cell(tr, String(row.batch_no), "n");
    cell(tr, String(row.temperature_c), "n");
    cell(tr, String(row.rejects), "n");
    cell(tr, flags.join(", ") || "–", "flag");
    if (!flags.length) tr.lastElementChild.className = "flag flag--none";
    cell(tr, row.seal_hash ? row.seal_hash.slice(0, 8) : "–", "seal-h");
    body.append(tr);
  });
  $("record").hidden = rows.length === 0;

  const entryBody = $("entry-rows");
  entryBody.replaceChildren();
  entries.forEach((entry, index) => {
    const tr = document.createElement("tr");
    tr.id = `entry-${entry.id}`;
    const flags = [...(entry.flags || [])];
    for (const [fk, w] of Object.entries(entry.witness || {})) {
      if (w.status === "mismatch" || w.status === "unreadable") flags.push(`${fk} dial ${w.status}`);
    }
    if (entry.review) flags.push("REVIEWED");
    else if (entry.status === "needs_review") flags.push("NEEDS REVIEW");
    if (flags.length) tr.dataset.flag = entry.review ? "reviewed" : entry.status === "needs_review" ? "review" : "limit";
    cell(tr, String(index + 1).padStart(2, "0"), "sn num");
    cell(tr, time.format(new Date(entry.created_at)), "n");
    cell(tr, entry.register_label || `${entry.register_name || entry.register_id} v${entry.register_version}`);
    cell(tr, entry.station_name || entry.station_id);
    cell(tr, formatValues(entry.values));
    cell(tr, flags.join(", ") || "SAVED", "flag");
    if (!flags.length) tr.lastElementChild.className = "flag flag--none";
    cell(tr, entry.seal_hash ? entry.seal_hash.slice(0, 8) : "–", "seal-h");
    entryBody.append(tr);
  });
  $("entries-section").hidden = entries.length === 0;

  const empty = rows.length === 0 && entries.length === 0;
  $("state").hidden = !empty;
  $("state").textContent = "No records logged on this day.";
}
function renderReviews(reviews, entries = []) {
  const body = $("review-rows");
  body.replaceChildren();
  const labels = { accept_spoken: "Kept spoken", accept_dial: "Used dial", approve: "Approved", reject: "Rejected" };
  for (const review of reviews) {
    const tr = document.createElement("tr");
    const decision = labels[review.decision] || review.decision;
    cell(tr, time.format(new Date(review.created_at)), "n");
    cell(tr, `Production log v1 · Record ${review.row_id}`, "n");
    cell(tr, `${decision}${review.temperature_c == null ? "" : ` ${review.temperature_c} °C`}`, "flag");
    cell(tr, review.reviewer);
    cell(tr, review.seal_hash.slice(0, 8), "seal-h");
    tr.lastElementChild.title = review.seal_hash;
    body.append(tr);
  }
  let entryReviewCount = 0;
  for (const entry of entries) {
    if (!entry.review) continue;
    entryReviewCount++;
    const tr = document.createElement("tr");
    const rev = entry.review;
    const decision = labels[rev.decision] || rev.decision;
    const regLabel = entry.register_label || `${entry.register_name || entry.register_id} v${entry.register_version}`;
    cell(tr, time.format(new Date(rev.created_at)), "n");
    cell(tr, `${regLabel} · Entry ${entry.id}`, "n");
    cell(tr, `${decision}${rev.labelled_reading == null ? "" : ` ${rev.labelled_reading}`}`, "flag");
    cell(tr, rev.reviewer);
    cell(tr, entry.seal_hash ? entry.seal_hash.slice(0, 8) : "–", "seal-h");
    body.append(tr);
  }
  $("review-register").hidden = reviews.length === 0 && entryReviewCount === 0;
}
async function load(day) {
  const url = new URL(location.href);
  url.searchParams.set("date", day);
  history.replaceState(null, "", url);
  $("csv").href = `/api/rows.csv?from=${day}&to=${day}`;
  $("date").textContent = longDate.format(new Date(`${day}T00:00:00Z`));
  $("state").hidden = false;
  $("state").textContent = "Reading the register…";
  $("seal-status").textContent = "Checking chain…";
  $("stamp").hidden = true;
  $("review-register").hidden = true;
  try {
    const [config, data, reviewed] = await Promise.all(["/api/config", `/api/rows.json?from=${day}&to=${day}`, `/api/reviews?from=${day}&to=${day}`].map(async (path) => {
      const response = await fetch(path, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    }));
    render(config.station, data.rows, data.entries || []);
    renderReviews(reviewed.reviews, data.entries || []);
    try {
      const response = await fetch("/api/seal/verify", { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const result = await response.json();
      $("seal-status").textContent = result.ok ? `Chain verified · ${result.checked} observations · no breaks` : `Chain verification failed · ${result.broken_kind || "observation"} ${result.broken_at ?? "unknown"}`;
      $("seal-status").dataset.result = result.ok ? "ok" : "error";
      $("seal-status").setAttribute("role", result.ok ? "status" : "alert");
      $("stamp").hidden = !result.ok;
    } catch {
      $("seal-status").textContent = "Chain verification unavailable";
      $("seal-status").dataset.result = "error";
    }
  } catch {
    $("record").hidden = true;
    $("state").textContent = "Server unreachable. Reload the page to try again.";
    $("seal-status").textContent = "Chain verification unavailable";
    $("seal-status").dataset.result = "error";
  }
}
const requestedDay = new URLSearchParams(location.search).get("date");
const day = /^\d{4}-\d{2}-\d{2}$/.test(requestedDay || "") && !Number.isNaN(Date.parse(`${requestedDay}T00:00:00Z`)) ? requestedDay : todayIst();
$("day").value = day;
$("day").max = todayIst();
$("day").addEventListener("change", () => { if ($("day").value) load($("day").value); });
$("print").addEventListener("click", () => print());
load(day);
