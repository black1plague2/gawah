// Shift handover for the next supervisor. The server returns five lines it has already checked
// against the records (or a plain template built from them); this file only shows and copies them.
const $ = id => document.getElementById(id);
const write = $("handover-write");
const status = $("handover-status");
const result = $("handover-result");
const list = $("handover-lines");
const source = $("handover-source");
const copy = $("handover-copy");
const langButtons = Array.from(document.querySelectorAll("[data-handover-lang]"));
const stationSelect = $("handover-station");
const registerSelect = $("handover-register");
let lang = "en";
let controller = null;
let requestId = 0;
let lines = [];

function stationId() {
  if (stationSelect && stationSelect.value) return stationSelect.value;
  const params = new URL(location.href).searchParams;
  return params.get("station_id") || params.get("station") || undefined;
}

function registerId() {
  if (registerSelect && registerSelect.value) return registerSelect.value;
  const params = new URL(location.href).searchParams;
  return params.get("register_id") || params.get("register") || undefined;
}

function clearResult() {
  lines = [];
  result.hidden = true;
  list.replaceChildren();
  source.textContent = "";
}

for (const button of langButtons) {
  button.addEventListener("click", () => {
    lang = button.dataset.handoverLang;
    for (const other of langButtons) other.setAttribute("aria-pressed", String(other === button));
    clearResult(); // the old lines are in the other language; press Write again
  });
}

if (stationSelect) stationSelect.addEventListener("change", clearResult);
if (registerSelect) registerSelect.addEventListener("change", clearResult);

window.addEventListener("popstate", () => {
  requestId++;
  controller?.abort();
  controller = null;
  write.disabled = false;
  clearResult();
  status.textContent = "Station changed. Write the handover again.";
});

write.addEventListener("click", async () => {
  if (controller) return;
  clearResult();
  const station = stationId();
  const register = registerId();
  const id = ++requestId;
  const active = new AbortController();
  controller = active;
  const timer = setTimeout(() => active.abort(), 40000);
  write.disabled = true;
  status.textContent = "Writing the handover, up to 30 s…";
  try {
    const response = await fetch("/api/analyst/handover", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({lang, ...(station ? {station_id: station} : {}), ...(register ? {register_id: register} : {})}),
      signal: active.signal,
    });
    let data;
    try { data = await response.json(); }
    catch { throw Error("Could not read the handover. Try again."); }
    if (id !== requestId || station !== stationId() || register !== registerId()) return;
    if (!response.ok) throw Error(typeof data.message === "string" ? data.message : "The handover is unavailable. Try again.");
    if (!Array.isArray(data.lines) || !data.lines.length || !data.lines.every(line => typeof line === "string")) {
      throw Error("Could not read the handover. Try again.");
    }
    lines = data.lines;
    for (const line of lines) {
      const item = document.createElement("li");
      item.textContent = line;
      list.append(item);
    }
    const hi = data.lang === "hi";
    source.textContent = data.source === "model"
      ? (hi ? "आज के रिकॉर्ड से संख्याएँ जाँची गई हैं; सुझाव मॉडल का है।" : "Numbers checked against today's records; the suggestion is the model's.")
      : (hi ? "आज के रिकॉर्ड से सीधे बनाया गया।" : "Built directly from today's records.");
    result.hidden = false;
    status.textContent = "Handover ready. Copy it to share with the next supervisor.";
  } catch (error) {
    if (id !== requestId || station !== stationId()) return;
    status.textContent = error.name === "AbortError" ? "The request stopped. Try again." :
      (error instanceof TypeError ? "Could not reach Gawah. Check your connection and try again." : error.message);
  } finally {
    clearTimeout(timer);
    if (id === requestId) {
      controller = null;
      write.disabled = false;
    }
  }
});

copy.addEventListener("click", async () => {
  if (!lines.length) return;
  try {
    await navigator.clipboard.writeText(lines.join("\n"));
    status.textContent = "Copied.";
  } catch {
    status.textContent = "Could not copy. Select the text above and copy it.";
  }
});
