import { api, h, me, sayPair, signOut } from "/accounts/accounts.js";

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
  if (result.ok) show("ok", "This phone is now a station. Open the worker screen next.", "यह फ़ोन अब स्टेशन है। अब कर्मचारी स्क्रीन खोलें।"); else showFail(result);
});
wire("worker-form", (f) => ({ role: "worker", name: f.name.value, pin: f.pin.value }), "/api/users", "Worker added", "कर्मचारी जुड़ गया");
wire("sup-form", (f) => ({ role: "supervisor", name: f.name.value, email: f.email.value, password: f.password.value }),
  "/api/users", "Supervisor added", "सुपरवाइज़र जुड़ गया");

L.onChange(() => { paint(); if (shown.en) show(shown.kind, shown.en, shown.hi); });

const status = await me();
if (!status.authenticated || status.role === "worker") {
  location.href = "/signin";
} else {
  current = status;
  factoryName = status.factory ? status.factory.name : "";
  document.getElementById("who").textContent = status.user ? status.user.name : "";
  document.getElementById("sup-card").hidden = status.role !== "owner";
  await load();
}
