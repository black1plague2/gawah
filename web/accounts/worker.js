import { api, fail, h, me, notice } from "/accounts/accounts.js";
import { afterWorkerLogin } from "/accounts/redirect.js";

const $ = (id) => document.getElementById(id);
const L = window.GawahLang;
const msg = $("msg");
const sections = ["pick", "pin", "in", "setup"];
let chosen = null;
let digits = "";
let busy = false;

function show(name) {
  for (const id of sections) $(id).hidden = id !== name;
}

function paintDots() {
  [...$("dots").children].forEach((dot, i) => { dot.dataset.on = String(i < digits.length); });
}

function destination(factory) {
  let next = null, lastStation = null;
  try { next = new URLSearchParams(location.search).get("next"); } catch { /* ignore */ }
  try { lastStation = window.localStorage.getItem("gawah.lastStation"); } catch { /* ignore */ }
  return afterWorkerLogin({ next, demo: Boolean(factory && factory.demo), lastStation });
}

async function submit() {
  busy = true;
  const result = await api("POST", "/api/auth/worker-login", { worker_id: chosen.id, pin: digits });
  busy = false;
  digits = "";
  paintDots();
  if (result.ok) {
    location.href = destination(result.data && result.data.factory);
    return;
  }
  fail(msg, result);
  if (result.data && (result.data.error === "locked" || result.data.error === "too_many_attempts")) pickScreen();
}

function press(key) {
  if (busy) return;
  notice(msg, "", "");
  if (key === "back") digits = digits.slice(0, -1);
  else if (digits.length < 4) digits += key;
  paintDots();
  if (digits.length === 4) submit();
}

function buildKeypad() {
  const keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "back"];
  $("keypad").replaceChildren(...keys.map((k) => k === "" ? h("span") : h("button", {
    class: "btn", type: "button", "aria-label": k === "back" ? L.pick("Delete", "मिटाएँ") : k, "data-aria-en": k === "back" ? "Delete" : null, "data-aria-hi": k === "back" ? "मिटाएँ" : null, onclick: () => press(k),
  }, k === "back" ? "⌫" : k)));
}

async function pickScreen() {
  const result = await api("GET", "/api/auth/workers");
  if (!result.ok) { show("setup"); return; }
  const people = result.data.workers;
  $("names").replaceChildren(...people.map((p) => h("button", {
    class: "btn", type: "button", onclick: () => { chosen = p; digits = ""; paintDots(); $("who").textContent = p.name; show("pin"); },
  }, p.name)));
  $("empty").hidden = people.length > 0;
  show("pick");
}

$("back").addEventListener("click", () => { digits = ""; notice(msg, "", ""); pickScreen(); });
$("signout").addEventListener("click", async () => { await api("POST", "/api/auth/logout"); location.reload(); });
buildKeypad();

const status = await me();
if (status.role === "worker" && status.user) {
  const paintHello = () => { $("hello").textContent = L.pick(`Hello, ${status.user.name}`, `नमस्ते, ${status.user.name}`); };
  paintHello();
  L.onChange(paintHello);
  show("in");
} else if (status.role === "device" || status.role === "owner" || status.role === "supervisor") {
  await pickScreen();
} else {
  show("setup");
}
