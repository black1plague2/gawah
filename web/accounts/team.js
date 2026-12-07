import { api, h, me, sayPair, signOut, upload } from "/accounts/accounts.js";

const L = window.GawahLang;
const p = (en, hi) => L.pick(en, hi);
const msg = document.getElementById("msg");
const list = document.getElementById("people");
const ROLE = { owner: ["Owner", "मालिक"], supervisor: ["Supervisor", "सुपरवाइज़र"], worker: ["Worker", "कर्मचारी"] };
let current = null;
let people = [];
let factoryName = "";
let shown = { kind: "", en: "", hi: "" };

function show(kind, en, hi) {
  shown = { kind, en, hi: hi || en };
  msg.textContent = p(shown.en, shown.hi);
  msg.dataset.kind = kind;
  msg.hidden = !en;
}

function showFail(result) {
  const data = result.data || {};
  const pair = sayPair(data.error);
  let en = pair ? pair[1] : (data.message || data.error || "Error");
  let hi = pair ? pair[0] : en;
  if (typeof data.attempts_left === "number") {
    en += ` (${data.attempts_left} tries left)`;
    hi += ` (बचे प्रयास ${data.attempts_left})`;
  }
  show("error", en, hi);
}

async function act(url, body, doneEn, doneHi) {
  const result = await api("POST", url, body);
  if (result.ok) { show("ok", doneEn, doneHi); await load(); } else showFail(result);
  return result.ok;
}

function person(u) {
  const actions = h("div", { class: "row-actions" });
  const canManage = u.role !== "owner" && !(current.role === "supervisor" && u.role !== "worker");
  if (canManage) {
    if (u.role === "worker" && u.active) {
      actions.append(h("button", { class: "btn btn--quiet", type: "button", onclick: () => {
        const pin = prompt(p(`${u.name}: new 4-digit PIN`, `${u.name}: नया 4 अंकों का PIN`));
        if (pin) act(`/api/users/${u.id}/pin`, { pin }, "PIN changed", "PIN बदल गया");
      } }, p("Change PIN", "PIN बदलें")));
      if (u.locked_seconds) {
        actions.append(h("button", { class: "btn btn--quiet", type: "button",
          onclick: () => act(`/api/users/${u.id}/unlock`, undefined, "Unlocked", "अनलॉक हो गया") }, p("Unlock", "अनलॉक करें")));
      }
    }
    actions.append(h("button", { class: "btn btn--ghost", type: "button",
      onclick: () => act(`/api/users/${u.id}/active`, { active: !u.active },
        u.active ? "Switched off" : "Switched on", u.active ? "बंद किया" : "चालू किया") },
      u.active ? p("Switch off", "बंद करें") : p("Switch on again", "फिर चालू करें")));
  }
  const role = ROLE[u.role] || [u.role, u.role];
  const badges = h("div", { class: "person-badges" }, h("span", { class: "pill pill--pending" }, p(role[0], role[1])));
  if (!u.active) badges.append(h("span", { class: "pill pill--offline" }, p("Off", "बंद")));
  if (u.locked_seconds) badges.append(h("span", { class: "pill pill--review" }, p("PIN locked", "PIN लॉक")));
  const lines = [h("div", { class: "person-top" }, h("b", {}, u.name), badges)];
  if (u.email) lines.push(h("span", { class: "meta" }, u.email));
  return h("li", { class: "person", "data-active": String(u.active) }, ...lines, actions);
}

function paint() {
  list.replaceChildren(...people.map(person));
  if (factoryName) document.getElementById("factory").textContent = factoryName;
}

async function load() {
  const result = await api("GET", "/api/users");
  if (!result.ok) { showFail(result); return; }
  people = result.data.users;
  paint();
}

function wire(id, build, url, doneEn, doneHi) {
  const form = document.getElementById(id);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (await act(url, build(form), doneEn, doneHi)) form.reset();
  });
}

document.getElementById("signout").addEventListener("click", signOut);
document.getElementById("make-station").addEventListener("click", async () => {
  const result = await api("POST", "/api/auth/device", { label: "Shared phone" });
  if (result.ok) location.href = "/worker"; else showFail(result);
});
wire("worker-form", (f) => ({ role: "worker", name: f.name.value, pin: f.pin.value }), "/api/users", "Worker added", "कर्मचारी जुड़ गया");
wire("sup-form", (f) => ({ role: "supervisor", name: f.name.value, email: f.email.value, password: f.password.value }),
  "/api/users", "Supervisor added", "सुपरवाइज़र जुड़ गया");

const brandForm = document.getElementById("brand-form");
const logoImg = document.getElementById("brand-logo");
const logoRemove = document.getElementById("brand-remove");

function paintBrand(view) {
  brandForm.name_hi.value = view.name_hi || "";
  logoImg.hidden = !view.logo_url;
  if (view.logo_url) logoImg.src = view.logo_url;
  logoRemove.hidden = !view.logo_url;
}

async function loadBrand() {
  const result = await api("GET", "/api/branding");
  if (result.ok) paintBrand(result.data);
}

async function brandAct(result, doneEn, doneHi) {
  if (result.ok) { paintBrand(result.data); show("ok", doneEn, doneHi); } else showFail(result);
}

brandForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  brandAct(await api("PUT", "/api/branding", { name_hi: brandForm.name_hi.value }), "Name saved", "नाम सेव हो गया");
});
document.getElementById("brand-file").addEventListener("change", async (event) => {
  const input = event.target;
  const file = input.files && input.files[0];
  if (!file) return;
  if (file.size > 200 * 1024) show("error", "The logo must be at most 200 KB", "लोगो 200 KB से बड़ा नहीं होना चाहिए");
  else await brandAct(await upload("POST", "/api/branding/logo", file), "Logo saved", "लोगो सेव हो गया");
  input.value = "";
});
logoRemove.addEventListener("click", async () => brandAct(await api("DELETE", "/api/branding/logo"), "Logo removed", "लोगो हटा दिया"));

L.onChange(() => { paint(); if (shown.en) show(shown.kind, shown.en, shown.hi); });

const status = await me();
if (!status.authenticated || status.role === "worker") {
  location.href = "/signin";
} else {
  current = status;
  factoryName = status.factory ? status.factory.name : "";
  document.getElementById("who").textContent = status.user ? status.user.name : "";
  document.getElementById("sup-card").hidden = status.role !== "owner";
  document.getElementById("brand-card").hidden = status.role !== "owner";
  if (status.role === "owner") await loadBrand();
  await load();
}
