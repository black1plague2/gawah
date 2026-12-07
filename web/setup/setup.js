const msgEl = document.getElementById("setup-msg");
const whoEl = document.getElementById("who");
const stepTabs = Array.from(document.querySelectorAll(".step-tab"));
const stepPanels = [1, 2, 3, 4, 5].map((n) => document.getElementById(`step-${n}`));

const factoryForm = document.getElementById("factory-form");
const factoryNameIn = document.getElementById("factory-name");
const errFactoryName = document.getElementById("err-factory-name");
const demoNote = document.getElementById("demo-factory-note");

const tplChoicesEl = document.getElementById("tpl-choices");
const saveTemplatesBtn = document.getElementById("save-templates-btn");

const stationForm = document.getElementById("station-form");
const stNameIn = document.getElementById("st-name");
const stNameHiIn = document.getElementById("st-name-hi");
const stIdIn = document.getElementById("st-id");
const stMachinesIn = document.getElementById("st-machines");
const stationRegChoicesEl = document.getElementById("station-reg-choices");
const stationsListEl = document.getElementById("stations-list");
const errStName = document.getElementById("err-st-name");
const errStId = document.getElementById("err-st-id");
const errStRegs = document.getElementById("err-st-regs");

const workerForm = document.getElementById("worker-form");
const wkNameIn = document.getElementById("wk-name");
const wkPinIn = document.getElementById("wk-pin");
const errWkName = document.getElementById("err-wk-name");
const errWkPin = document.getElementById("err-wk-pin");
const workersListEl = document.getElementById("workers-list");

const setupSummaryEl = document.getElementById("setup-summary");

let currentStep = 1;
let authState = null;
let templates = [];
let registers = [];
let stations = [];
let workers = [];
let selectedTemplates = new Set(["production"]);

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (v === true) node.setAttribute(k, "");
    else if (v !== false && v != null) node.setAttribute(k, v);
  }
  for (const c of children.flat()) if (c != null) node.append(c);
  return node;
}

function showMsg(kind, text) {
  msgEl.dataset.kind = kind;
  msgEl.textContent = text;
  msgEl.hidden = !text;
}

function setErr(errEl, text) {
  errEl.textContent = text || "";
  errEl.hidden = !text;
}

function slugify(text) {
  return String(text || "")
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "-")
    .replace(/^[^a-z]+/, "")
    .replace(/-+/g, "-")
    .replace(/[-_]+$/, "")
    .slice(0, 40);
}

function goToStep(step) {
  currentStep = step;
  stepPanels.forEach((panel, idx) => {
    panel.hidden = idx + 1 !== step;
  });
  stepTabs.forEach((tab) => {
    const n = Number(tab.dataset.step);
    if (n === step) tab.setAttribute("aria-current", "step");
    else tab.removeAttribute("aria-current");
    const done =
      (n === 1 && Boolean(factoryNameIn.value.trim())) ||
      (n === 2 && registers.some((r) => !r.builtin)) ||
      (n === 3 && stations.length > 0) ||
      (n === 4 && workers.length > 0);
    tab.dataset.done = done ? "true" : "false";
  });
  if (step === 3) renderStationRegisterChoices();
  if (step === 5) renderSummary();
}

function renderTemplateChoices() {
  tplChoicesEl.replaceChildren();
  const existingIds = new Set(registers.map((r) => r.id));
  for (const t of templates) {
    const checked = selectedTemplates.has(t.id) || (t.id !== "production" && existingIds.has(t.id));
    const cb = el("input", { type: "checkbox", value: t.id, checked });
    cb.addEventListener("change", () => {
      if (cb.checked) selectedTemplates.add(t.id);
      else selectedTemplates.delete(t.id);
    });
    const fieldCount = (t.fields || []).length;
    tplChoicesEl.append(
      el(
        "label",
        { class: "tpl-card" },
        cb,
        el(
          "div",
          {},
          el("span", { lang: "hi" }, t.name_hi || t.name_en),
          el("strong", {}, t.name_en),
          el("small", {}, `${fieldCount} fields`)
        )
      )
    );
  }
}

function renderStationRegisterChoices() {
  stationRegChoicesEl.replaceChildren();
  const customRegs = registers.filter((r) => !r.builtin);
  const defaultChecked = customRegs.length ? customRegs[0].id : registers[0]?.id;
  for (const r of registers) {
    const cb = el("input", { type: "checkbox", value: r.id, checked: r.id === defaultChecked });
    stationRegChoicesEl.append(
      el(
        "label",
        { class: "tpl-card" },
        cb,
        el(
          "div",
          {},
          el("span", { lang: "hi" }, r.name_hi || r.name_en),
          el("strong", {}, r.name_en),
          el("small", {}, `${r.id} · v${r.version}`)
        )
      )
    );
  }
}

function renderStations() {
  stationsListEl.replaceChildren();
  if (!stations.length) {
    stationsListEl.append(el("li", { class: "item-row" }, el("span", { class: "muted" }, "No stations yet. / अभी कोई स्टेशन नहीं।")));
    return;
  }
  for (const s of stations) {
    const regs = (s.register_ids || []).join(", ");
    const machines = (s.machines || []).map((m) => m.name).join(", ");
    stationsListEl.append(
      el(
        "li",
        { class: "item-row" },
        el(
          "div",
          {},
          el("b", {}, `${s.name}${s.name_hi ? ` · ${s.name_hi}` : ""}`),
          el("small", {}, `ID: ${s.id} · Registers: ${regs}${machines ? ` · Machines: ${machines}` : ""}`)
        ),
        el("a", { class: "btn btn--quiet", href: `/s/${encodeURIComponent(s.id)}` }, "Open")
      )
    );
  }
}

function renderWorkers() {
  workersListEl.replaceChildren();
  if (!workers.length) {
    workersListEl.append(el("li", { class: "item-row" }, el("span", { class: "muted" }, "No workers added yet. / अभी कोई कर्मचारी नहीं।")));
    return;
  }
  for (const w of workers) {
    workersListEl.append(
      el(
        "li",
        { class: "item-row" },
        el("div", {}, el("b", {}, w.name), el("small", {}, w.active ? "Active · चालू" : "Inactive"))
      )
    );
  }
}

function renderSummary() {
  const customCount = registers.filter((r) => !r.builtin).length;
  setupSummaryEl.replaceChildren(
    el("div", { class: "summary-box" }, el("span", {}, "Factory · कारखाना"), el("b", {}, factoryNameIn.value.trim() || "—")),
    el("div", { class: "summary-box" }, el("span", {}, "Registers · रजिस्टर"), el("b", {}, String(customCount || registers.length))),
    el("div", { class: "summary-box" }, el("span", {}, "Stations · स्टेशन"), el("b", {}, String(stations.length))),
    el("div", { class: "summary-box" }, el("span", {}, "Workers · कर्मचारी"), el("b", {}, String(workers.length)))
  );
}

async function refreshData() {
  const [tplRes, regRes, stRes, usrRes] = await Promise.all([
    fetch("/api/templates", { credentials: "same-origin" }),
    fetch("/api/registers", { credentials: "same-origin" }),
    fetch("/api/stations", { credentials: "same-origin" }),
    fetch("/api/users", { credentials: "same-origin" }),
  ]);
  if (tplRes.ok) templates = (await tplRes.json()).templates || [];
  if (regRes.ok) registers = (await regRes.json()).registers || [];
  if (stRes.ok) stations = (await stRes.json()).stations || [];
  if (usrRes.ok) workers = ((await usrRes.json()).users || []).filter((u) => u.role === "worker");
  renderTemplateChoices();
  renderStationRegisterChoices();
  renderStations();
  renderWorkers();
  renderSummary();
}

factoryForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  showMsg("", "");
  const name = factoryNameIn.value.trim();
  if (!name) {
    setErr(errFactoryName, "Enter your factory name. / कारखाने का नाम लिखें।");
    return;
  }
  setErr(errFactoryName, "");
  if (authState?.factory?.demo) {
    goToStep(2);
    return;
  }
  const res = await fetch("/api/studio/factory", {
    method: "PUT",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showMsg("error", data.message || "Could not update factory name.");
    return;
  }
  showMsg("ok", `Factory saved: ${data.name}`);
  goToStep(2);
});

saveTemplatesBtn.addEventListener("click", async () => {
  showMsg("", "");
  const existingIds = new Set(registers.map((r) => r.id));
  const picked = Array.from(selectedTemplates);
  if (!picked.length && registers.length === 0) {
    showMsg("error", "Pick at least one template. / कम से कम एक रजिस्टर चुनें।");
    return;
  }
  for (const tid of picked) {
    const already = tid === "production" ? existingIds.has("production_log") : existingIds.has(tid);
    if (already) continue;
    const res = await fetch("/api/registers/from-template", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ template_id: tid }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      showMsg("error", data.message || `Failed creating ${tid}`);
      return;
    }
  }
  await refreshData();
  showMsg("ok", "Registers ready! Now add your stations or machines. / रजिस्टर तैयार हैं।");
  goToStep(3);
});

stNameIn.addEventListener("input", () => {
  if (!stIdIn.dataset.touched) stIdIn.value = slugify(stNameIn.value);
});
stIdIn.addEventListener("input", () => {
  stIdIn.dataset.touched = "1";
});

stationForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  showMsg("", "");
  setErr(errStName, "");
  setErr(errStId, "");
  setErr(errStRegs, "");

  const name = stNameIn.value.trim();
  const name_hi = stNameHiIn.value.trim();
  const id = stIdIn.value.trim();
  const regIds = Array.from(stationRegChoicesEl.querySelectorAll("input:checked")).map((i) => i.value);
  const machines = stMachinesIn.value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean)
    .map((m) => ({ name: m, name_hi: "" }));
  // Left blank: the station is its own single machine, so the Machine field has something to pick.
  if (!machines.length && name) machines.push({ name, name_hi });

  let bad = false;
  if (!name) { setErr(errStName, "Enter station name. / स्टेशन का नाम लिखें।"); bad = true; }
  if (!/^[a-z][a-z0-9_-]{0,39}$/.test(id)) { setErr(errStId, "Use lowercase letters, numbers, - or _. / छोटे अक्षर व अंक लिखें।"); bad = true; }
  if (!regIds.length) { setErr(errStRegs, "Select at least one register. / कम से कम एक रजिस्टर चुनें।"); bad = true; }
  if (bad) return;

  const res = await fetch("/api/stations", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, name, name_hi, machines, register_ids: regIds }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showMsg("error", data.message || "Could not add station.");
    return;
  }
  stationForm.reset();
  delete stIdIn.dataset.touched;
  await refreshData();
  showMsg("ok", `Station '${data.name}' added ✓`);
});

workerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  showMsg("", "");
  setErr(errWkName, "");
  setErr(errWkPin, "");

  const name = wkNameIn.value.trim();
  const pin = wkPinIn.value.trim();
  let bad = false;
  if (!name) { setErr(errWkName, "Enter worker name. / नाम लिखें।"); bad = true; }
  if (!/^\d{4}$/.test(pin)) { setErr(errWkPin, "PIN must be 4 digits. / PIN 4 अंकों का होना चाहिए।"); bad = true; }
  if (bad) return;

  const res = await fetch("/api/users", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ role: "worker", name, pin }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (data.error === "weak_pin") setErr(errWkPin, data.message);
    else showMsg("error", data.message || "Could not add worker.");
    return;
  }
  workerForm.reset();
  await refreshData();
  showMsg("ok", `Worker '${data.user.name}' added ✓`);
});

stepTabs.forEach((tab) => {
  tab.addEventListener("click", () => goToStep(Number(tab.dataset.step)));
});
document.querySelectorAll("[data-goto]").forEach((btn) => {
  btn.addEventListener("click", () => goToStep(Number(btn.dataset.goto)));
});

async function init() {
  const res = await fetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" });
  authState = await res.json();
  if (authState.auth_required && !authState.authenticated) {
    location.assign("/signin");
    return;
  }
  if (authState.role !== "owner" && authState.role !== "demo") {
    showMsg("error", "Owner sign-in required for factory setup. / सेटअप केवल मालिक के लिए है।");
  }
  whoEl.textContent = [authState.factory?.name, authState.user?.name].filter(Boolean).join(" · ");
  factoryNameIn.value = authState.factory?.name || "";
  demoNote.hidden = !authState.factory?.demo;
  await refreshData();
  goToStep(1);
}

init();
