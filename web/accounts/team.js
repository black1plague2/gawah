import { api, fail, h, me, notice, say, signOut } from "/accounts/accounts.js";

const msg = document.getElementById("msg");
const list = document.getElementById("people");
const ROLE = { owner: "मालिक · Owner", supervisor: "सुपरवाइज़र · Supervisor", worker: "कर्मचारी · Worker" };
let current = null;

async function act(url, body, done) {
  const result = await api("POST", url, body);
  if (result.ok) { notice(msg, "ok", done); await load(); } else fail(msg, result);
  return result.ok;
}

function person(u) {
  const actions = h("div", { class: "row-actions" });
  const canManage = u.role !== "owner" && !(current.role === "supervisor" && u.role !== "worker");
  if (canManage) {
    if (u.role === "worker" && u.active) {
      actions.append(h("button", { class: "btn btn--quiet", type: "button", onclick: () => {
        const pin = prompt(`${u.name}: नया 4 अंकों का PIN`);
        if (pin) act(`/api/users/${u.id}/pin`, { pin }, "PIN बदल गया");
      } }, "PIN बदलें"));
      if (u.locked_seconds) {
        actions.append(h("button", { class: "btn btn--quiet", type: "button",
          onclick: () => act(`/api/users/${u.id}/unlock`, undefined, "अनलॉक हो गया") }, "अनलॉक करें"));
      }
    }
    actions.append(h("button", { class: "btn btn--quiet", type: "button",
      onclick: () => act(`/api/users/${u.id}/active`, { active: !u.active }, u.active ? "बंद किया" : "चालू किया") },
      u.active ? "बंद करें" : "फिर चालू करें"));
  }
  const meta = [ROLE[u.role], u.email, !u.active && "बंद", u.locked_seconds && "PIN लॉक"].filter(Boolean).join(" · ");
  return h("li", { class: "person", "data-active": String(u.active) }, h("b", {}, u.name), h("span", { class: "meta" }, meta), actions);
}

async function load() {
  const result = await api("GET", "/api/users");
  if (!result.ok) { fail(msg, result); return; }
  list.replaceChildren(...result.data.users.map(person));
}

function wire(id, build, url, done) {
  const form = document.getElementById(id);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (await act(url, build(form), done)) form.reset();
  });
}

document.getElementById("signout").addEventListener("click", signOut);
document.getElementById("make-station").addEventListener("click", async () => {
  const result = await api("POST", "/api/auth/device", { label: "Shared phone" });
  if (result.ok) notice(msg, "ok", "यह फ़ोन अब स्टेशन है। अब /worker खोलें"); else fail(msg, result);
});
wire("worker-form", (f) => ({ role: "worker", name: f.name.value, pin: f.pin.value }), "/api/users", "कर्मचारी जुड़ गया");
wire("sup-form", (f) => ({ role: "supervisor", name: f.name.value, email: f.email.value, password: f.password.value }),
  "/api/users", "सुपरवाइज़र जुड़ गया");

const status = await me();
if (!status.authenticated || status.role === "worker") {
  location.href = "/signin";
} else {
  current = status;
  document.getElementById("factory").textContent = status.factory ? status.factory.name : "टीम";
  document.getElementById("who").textContent = status.user ? status.user.name : "";
  document.getElementById("sup-card").hidden = status.role !== "owner";
  await load();
}
