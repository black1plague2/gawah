// Text-only Owner Analyst. Results belong to the station and request that produced them.
const $ = id => document.getElementById(id);
const form = $("analyst-form");
const question = $("analyst-question");
const submit = $("analyst-submit");
const status = $("analyst-status");
const result = $("analyst-result");
const answer = $("analyst-answer");
const figures = $("analyst-figures");
const figuresSection = $("analyst-figures-section");
let controller = null;
let requestId = 0;

function stationId() {
  const params = new URL(location.href).searchParams;
  return params.get("station_id") || params.get("station") || undefined;
}

function clearAnswer() {
  result.hidden = true;
  answer.textContent = "";
  figures.replaceChildren();
  figuresSection.hidden = true;
}

function setBusy(busy) {
  submit.disabled = busy;
  form.setAttribute("aria-busy", String(busy));
}

for (const example of document.querySelectorAll("[data-analyst-example]")) {
  example.addEventListener("click", () => {
    question.value = example.textContent.trim();
    question.focus();
  });
}

// /dashboard?ask=... (the /demo fast path) prefills the box and brings it into view; the visitor presses Ask.
const prefilled = new URLSearchParams(location.search).get("ask");
if (prefilled) {
  document.body.classList.add("has-ask");
  question.value = prefilled.slice(0, 300);
  status.textContent = "Press Ask Gawah to send this question.";
  const show = () => $("analyst").scrollIntoView({ block: "start" });
  show();
  addEventListener("load", () => setTimeout(show, 300));
}

window.addEventListener("popstate", () => {
  requestId++;
  controller?.abort();
  controller = null;
  setBusy(false);
  clearAnswer();
  status.textContent = "Station changed. Ask your question again.";
});

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (controller) return;
  const text = question.value.trim();
  clearAnswer();
  if (!text || Array.from(text).length > 300) {
    status.textContent = !text ? "Enter a question about your records." : "Keep your question to 300 characters or fewer.";
    question.focus();
    return;
  }
  const station = stationId();
  const id = ++requestId;
  const active = new AbortController();
  controller = active;
  // The server stops at 40 s; this only frees the panel if that reply never arrives.
  const timer = setTimeout(() => active.abort(), 45000);
  setBusy(true);
  status.textContent = "Asking Gawah, up to 15 s…";
  try {
    const response = await fetch("/api/analyst", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({question: text, ...(station ? {station_id: station} : {})}),
      signal: active.signal,
    });
    let data;
    try { data = await response.json(); }
    catch { throw Error("Could not read the answer. Try again."); }
    if (id !== requestId || station !== stationId()) return;
    if (!response.ok) throw Error(typeof data.message === "string" ? data.message : "Ask Gawah is unavailable. Try again later.");
    if (typeof data.answer !== "string" || !data.answer.trim() || !Array.isArray(data.figures)) {
      throw Error("Could not read the answer. Try again.");
    }
    answer.textContent = data.answer;
    for (const figure of data.figures) {
      const item = document.createElement("li");
      item.textContent = `${figure.label}: ${figure.value} · ${figure.period}`;
      figures.append(item);
    }
    figuresSection.hidden = !data.figures.length;
    result.hidden = false;
    status.textContent = "Answer ready. The figures and their date ranges are listed below.";
  } catch (error) {
    if (id !== requestId || station !== stationId()) return;
    status.textContent = error.name === "AbortError" ? "The request stopped. Try again." :
      (error instanceof TypeError ? "Could not reach Gawah. Check your connection and try again." : error.message);
  } finally {
    clearTimeout(timer);
    if (id === requestId) {
      controller = null;
      setBusy(false);
    }
  }
});
