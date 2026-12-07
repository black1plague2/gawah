// The worker screen: one page, no menus. It reuses the operator's own pieces (the Live socket and microphone in
// /station/live.js, the photo upload in witness.js, the manual form in manual.js, the outbox in outbox.js) and
// only adds the screen around them. What the screen should say is decided in state.js (tested without a browser).
import { createLive, canCapture } from "/station/live.js";
import { createWitness } from "/station/witness.js";
import { createManual } from "/station/manual.js";
import { fromStationApi, toPayload, summarise } from "/station/register-schema.js";
import { createOutbox, openStore, fetchSender, watchConnection, webLock } from "/station/outbox.js";
import {
  pair, primaryLanguage, otherLanguage, connectionState, createReachability, watchSender, outcomeFor, todayLine, stationFromQr, stationFromPath,
  readBack, hasDialField, dialFieldKey, interpretLive, needsConfirm, notUnderstood,
} from "/worker-ui/state.js";

const $ = (id) => document.getElementById(id);
const LANG_KEY = "gawah.worker.lang";
const SPEECH_KEY = "bolo.lang"; // the speech language the operator screen remembers
const LAST_STATION_KEY = "gawah.lastStation"; // /worker uses it to send a signed-in worker back here
const HOLD_MIN_MS = 350;

const stationId = stationFromPath(location.pathname);
const store = (() => { try { return window.localStorage; } catch { return null; } })();
const remember = (key, value) => { try { store?.setItem(key, value); } catch { /* private mode: fine */ } };
const recall = (key) => { try { return store?.getItem(key) ?? null; } catch { return null; } };

let language = primaryLanguage(recall(LANG_KEY));
let station = null, register = null, schema = null, worker = null;
let branding = { name: "", name_hi: "", logo_url: null }; // the factory name and logo for the header (the logo is never cached)
let liveConfig = { configured: false, labels: null, code: "hi" };
let live = null, listening = null, pressedAt = 0, micTimer = 0;
let heardText = "", heardNow = "", replyNow = "", draft = null, photoId = null;
let outbox = null, queued = [], online = navigator.onLine !== false;
// Wi-Fi is not the same as our server: a light request every ~20 seconds, and every failed send, keep the dot honest.
const reachability = createReachability({
  ping: async () => { const r = await fetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" }); return r.status < 500; },
  onChange: (ok) => { paintConnection(); if (ok) outbox?.flush(); },
});
let count = null, promptsAvailable = new Set(), witness = null, manual = null;
let scanning = false, scanStream = null, scanHinted = false;
const sentBodies = new Map();

// ---------- text ----------
function paintPair(node, [hi, en]) {
  const [main, sub] = language === "en" ? [en, hi] : [hi, en];
  const a = document.createElement("span"), b = document.createElement("span");
  a.className = "main"; a.textContent = main; a.lang = language === "en" ? "en" : "hi";
  b.className = "sub"; b.textContent = sub; b.lang = language === "en" ? "hi" : "en";
  node.replaceChildren(a, b);
}

function paintStatic() {
  document.documentElement.lang = language;
  for (const node of document.querySelectorAll("[data-t]")) paintPair(node, pair(node.dataset.t));
  $("lang-toggle").textContent = language === "hi" ? pair("language")[0] : pair("language")[1];
}

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

function paintLines(list, lines) {
  list.replaceChildren(...lines.map((line) => {
    const li = el("li");
    const k = el("span", "k", language === "en" ? line.label_en : line.label_hi);
    k.append(el("small", null, language === "en" ? line.label_hi : line.label_en));
    li.append(k, el("span", "v", line.text));
    return li;
  }));
}

// ---------- header: the connection dot ----------
function paintConnection() {
  const state = connectionState({ online, queued: queued.length, reachable: reachability.reachable });
  const net = $("net");
  net.dataset.dot = state.dot;
  const [main] = language === "en" ? [state.label[1]] : [state.label[0]];
  const text = state.queued ? `${main} · ${state.queued} ${language === "en" ? pair("waiting")[1] : pair("waiting")[0]}` : main;
  $("net-text").textContent = text;
  net.setAttribute("aria-label", text);
  paintCount();
  witness?.refresh();
}

function paintCount() {
  const base = todayLine(count, language);
  $("count").textContent = queued.length ? `${base} · +${queued.length} ${language === "en" ? pair("waiting")[1] : pair("waiting")[0]}` : base;
}

async function refreshCount() {
  if (!stationId) return;
  try {
    const r = await fetch(`/api/worker/today?station=${encodeURIComponent(stationId)}`, { credentials: "same-origin" });
    if (!r.ok) throw new Error("count");
    const data = await r.json();
    count = Number.isInteger(data.count) ? data.count : null;
    remember(`gawah.count.${stationId}`, JSON.stringify({ date: data.date, count }));
  } catch {
    // Offline: the last count we saw today, never a guess.
    try {
      const saved = JSON.parse(recall(`gawah.count.${stationId}`) ?? "null");
      if (saved && count === null && saved.date === new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Kolkata" })) count = saved.count;
    } catch { /* ignore */ }
  }
  paintCount();
}

// ---------- spoken prompts (optional files: the page works without them) ----------
function playPrompt(key) {
  if (!promptsAvailable.has(key)) return;
  try {
    const audio = new Audio(`/worker-ui/audio/${key}.wav`);
    audio.play().catch(() => {});
  } catch { /* no audio: text is enough */ }
}

async function loadPrompts() {
  try {
    const r = await fetch("/api/worker/prompts", { credentials: "same-origin" });
    if (r.ok) promptsAvailable = new Set((await r.json()).available ?? []);
  } catch { /* none */ }
}

// ---------- the factory name and logo ----------
async function loadBranding() {
  try {
    const [me, brand] = await Promise.all([
      fetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" }).then((r) => r.json()),
      fetch("/api/branding", { credentials: "same-origin", cache: "no-store" }).then((r) => (r.ok ? r.json() : {})),
    ]);
    branding = { name: me?.factory?.name ?? "", name_hi: brand.name_hi ?? "", logo_url: brand.logo_url ?? null };
    remember("gawah.brand", JSON.stringify({ name: branding.name, name_hi: branding.name_hi }));
  } catch {
    try { branding = { ...branding, ...JSON.parse(recall("gawah.brand") ?? "{}"), logo_url: null }; } catch { /* no name offline: fine */ }
  }
  paintBranding();
}

function paintBranding() {
  const name = language === "en" ? branding.name : (branding.name_hi || branding.name);
  const logo = $("wk-logo");
  $("wk-factory-name").textContent = name;
  if (branding.logo_url && logo.getAttribute("src") !== branding.logo_url) logo.src = branding.logo_url;
  logo.hidden = !branding.logo_url;
  logo.onerror = () => { logo.hidden = true; }; // offline: the logo simply is not there
  $("wk-factory").hidden = !name && !branding.logo_url;
  $("wk-factory").lang = language === "en" ? "en" : "hi";
}

// ---------- the result ----------
function clearResult() {
  $("result").hidden = true;
  $("result-lines").replaceChildren();
}

function showOutcome(outcome, values) {
  const box = $("result");
  box.dataset.tone = outcome.tone;
  paintPair($("result-text"), outcome.text);
  paintLines($("result-lines"), outcome.kind === "refused" ? [] : readBack(schema, values));
  box.hidden = false;
  box.scrollIntoView?.({ block: "nearest" });
  if (outcome.kind === "saved") playPrompt("save_ho_gaya");
  else if (outcome.kind === "queued") playPrompt("abhi_nahi_bheja");
}

function showRefusal(message) {
  showOutcome(outcomeFor({ refused: true }), {});
  const li = el("li");
  li.append(el("span", "k", message), el("span", "v", ""));
  $("result-lines").replaceChildren(li);
}

// ---------- the voice ----------
function setMic(state) {
  const mic = $("mic");
  mic.dataset.state = state;
  const key = state === "listening" ? "listening" : state === "thinking" ? "thinking" : "hold_to_speak";
  const [hi, en] = pair(key);
  $("mic-title").textContent = language === "en" ? en : hi;
  $("mic-note").textContent = language === "en" ? hi : en;
  mic.setAttribute("aria-pressed", String(state === "listening"));
}

function setMicAvailability() {
  const mic = $("mic");
  const why = !liveConfig.configured ? "voice_off" : !canCapture() ? "voice_unsupported" : null;
  mic.disabled = Boolean(why);
  if (why) {
    const [hi, en] = pair(why);
    $("mic-title").textContent = language === "en" ? en : hi;
    $("mic-note").textContent = language === "en" ? hi : en;
  } else setMic(mic.dataset.state === "disabled" ? "idle" : mic.dataset.state);
}

function speechCode() {
  const saved = recall(SPEECH_KEY);
  return ["hi", "mr", "gu", "ta"].includes(saved) ? saved : "hi";
}

function ensureLive() {
  if (live) return live;
  live = createLive({
    station: stationId, language: liveConfig.code, register: register?.id,
    onAudio() { /* the model is speaking */ },
    onMessage: onLiveMessage,
    onFallback() {
      live = null; listening = null;
      setMic("idle");
      draft = null; paintHeard();
      openManual(pair("live_stopped").join(" · "));
    },
  });
  if (photoId) live.witness(photoId);
  return live;
}

function dropLive() {
  clearTimeout(micTimer);
  live?.close();
  live = null; listening = null;
  setMic("idle");
}

function paintHeard() {
  const lines = draft ? readBack(schema, draft.values) : [];
  const shown = heardNow || heardText;
  $("heard-box").hidden = !(shown || replyNow || lines.length || draft?.say);
  $("heard").textContent = shown;
  $("reply").textContent = draft?.say || replyNow;
  paintLines($("draft-lines"), lines);
  $("yesno").hidden = !needsConfirm(draft);
}

function onLiveMessage(message) {
  const ev = interpretLive(message);
  if (!ev) return;
  if (ev.kind === "heard") {
    heardNow = ev.finished ? "" : heardNow + ev.text;
    heardText = ev.finished ? heardText + ev.text : heardText;
    if (ev.finished) heardNow = "";
    paintHeard();
  } else if (ev.kind === "reply") {
    replyNow = ev.finished ? "" : replyNow + ev.text;
    if (ev.finished) setMic("idle");
    paintHeard();
  } else if (ev.kind === "draft") {
    draft = ev;
    setMic("idle");
    if (notUnderstood(ev)) playPrompt("phir_se_boliye");
    paintHeard();
  } else if (ev.kind === "saved") {
    onVoiceSaved(ev);
  } else if (ev.kind === "discarded") {
    draft = null; heardText = ""; setMic("idle"); paintHeard();
  } else if (ev.kind === "flag") {
    replyNow = ev.text; paintHeard();
  } else if (ev.kind === "photo_expired") {
    witness?.reset(); photoId = null;
    const box = $("witness-message");
    box.dataset.tone = "bad"; box.textContent = pair("photo_expired").join(" · "); box.hidden = false;
  } else if (ev.kind === "error") {
    setMic("idle");
    showRefusal(ev.text);
  }
}

function onVoiceSaved(ev) {
  draft = null; heardText = ""; heardNow = ""; replyNow = "";
  photoId = null; witness?.drop?.("saved");
  paintHeard();
  setMic("idle");
  showOutcome(outcomeFor({ sent: true, status: ev.status }), ev.values);
  refreshCount();
}

function pressMic(event) {
  if ($("mic").disabled || listening) return;
  event.preventDefault();
  event.currentTarget?.setPointerCapture?.(event.pointerId);
  clearResult();
  $("witness-message").hidden = Boolean(!photoId);
  pressedAt = Date.now();
  try {
    listening = ensureLive().listen();
  } catch {
    listening = null;
    return;
  }
  setMic("listening");
  listening.done.finally(() => { clearTimeout(micTimer); if ($("mic").dataset.state === "thinking") micTimer = setTimeout(() => setMic("idle"), 25000); });
}

function releaseMic() {
  if (!listening) return;
  const current = listening;
  listening = null;
  if (Date.now() - pressedAt < HOLD_MIN_MS) {
    current.abort();
    live = null; // abort closes the socket
    setMic("idle");
    const [hi, en] = pair("hold_longer");
    replyNow = language === "en" ? en : hi;
    paintHeard();
    playPrompt("boliye");
    return;
  }
  current.stop();
  setMic("thinking");
  current.done.then(() => { if ($("mic").dataset.state === "thinking") micTimer = setTimeout(() => setMic("idle"), 25000); });
}

function answer(yes) {
  if (!live || !needsConfirm(draft)) return;
  const labels = liveConfig.labels ?? {};
  live.text(yes ? (labels.yes ?? "haan") : (labels.no ?? "nahi"));
  setMic("thinking");
}

// ---------- the outbox and manual entry ----------
async function startOutbox() {
  outbox = createOutbox({
    store: await openStore(), send: watchSender(fetchSender(), reachability.report), lock: webLock(),
    isOnline: () => navigator.onLine !== false,
    onChange: (list) => { queued = list; paintConnection(); paintUnsent(); },
    onSent: (entry, body) => { sentBodies.set(entry.key, body); },
  });
  watchConnection(outbox);
  queued = await outbox.list();
  paintConnection();
  outbox.flush();
  const reload = () => { refreshCount(); };
  outbox.store && window.addEventListener("online", reload);
}

async function saveEntry(payload, summary) {
  const done = await outbox.submit(payload, { endpoint: "/api/entries", meta: { summary }, waitMs: 6000 });
  if (!done.sent) {
    const kept = (await outbox.list()).find((e) => e.key === done.entry.key);
    if (kept?.state === "failed") {
      await outbox.discard(kept.key);
      throw Object.assign(new Error(kept.lastError ?? "Refused"), { status: kept.lastStatus });
    }
  }
  return done;
}

async function saveManual({ payload, values }) {
  const key = dialFieldKey(register);
  const withPhoto = photoId && key && values[key] != null ? { ...payload, witnesses: { [key]: photoId } } : payload;
  let done;
  try {
    done = await saveEntry(withPhoto, summarise(schema, values));
  } catch (err) {
    if (withPhoto === payload || !/witness/i.test(String(err?.message))) throw err;
    done = await saveEntry(payload, summarise(schema, values)); // the photo expired: save without it
  }
  const body = sentBodies.get(done.entry.key);
  sentBodies.delete(done.entry.key);
  photoId = null; witness?.drop?.("saved");
  $("witness-message").hidden = true;
  showOutcome(outcomeFor({ sent: done.sent, status: body?.status }), values);
  if (done.sent) refreshCount();
}

function openManual(reason = null) {
  if (!manual || manual.isOpen() || !schema) return;
  clearResult();
  manual.open({ reason });
}

function paintUnsent() {
  const list = $("unsent-list");
  list.replaceChildren(...queued.map((e) => {
    const li = el("li");
    li.append(el("span", null, e.meta?.summary ?? "Record"), el("br"),
      el("small", null, e.state === "failed" ? `Refused: ${e.lastError ?? ""}` : e.attempts ? "Will try again by itself" : "Waiting to send"));
    return li;
  }));
  if (!queued.length && $("unsent-dialog").open) $("unsent-dialog").close();
}

// ---------- scanning a machine sticker ----------
function stopScan() {
  scanning = false;
  scanStream?.getTracks().forEach((t) => t.stop());
  scanStream = null;
  $("scan-video").srcObject = null;
  if ($("scan-dialog").open) $("scan-dialog").close();
}

function loadJsQr() {
  if (window.jsQR) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = "/vendor/jsqr.js";
    s.onload = resolve; s.onerror = reject;
    document.head.append(s);
  });
}

function scanHint(key) {
  const [hi, en] = pair(key);
  $("scan-hint").textContent = `${language === "en" ? en : hi} · ${language === "en" ? hi : en}`;
}

function scanLoop() {
  if (!scanning) return;
  const video = $("scan-video"), canvas = $("scan-canvas");
  if (video.readyState >= 2 && video.videoWidth) {
    const scale = Math.min(1, 480 / video.videoWidth);
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const code = window.jsQR(image.data, image.width, image.height, { inversionAttempts: "dontInvert" });
    if (code) {
      const id = stationFromQr(code.data, location.origin);
      if (id) { stopScan(); location.assign(`/s/${id}`); return; }
      if (!scanHinted) { scanHinted = true; scanHint("scan_not_ours"); } // other codes are ignored, and never shown
    }
  }
  setTimeout(scanLoop, 150);
}

async function openScan() {
  scanHinted = false;
  scanHint("scan_hint");
  $("scan-dialog").showModal();
  try {
    scanStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
    $("scan-video").srcObject = scanStream;
    await $("scan-video").play();
    await loadJsQr();
    scanning = true;
    scanLoop();
  } catch {
    scanHint("scan_no_camera");
  }
}

// ---------- the station ----------
function resolveChoices(template) {
  const machines = (station.machines ?? []).map((m) => ({ value: m.name, label_en: m.name, label_hi: m.name_hi || m.name }));
  return { ...template, fields: template.fields.map((f) => f.choices_from === "station_machines" ? { ...f, choices: machines } : f) };
}

function chooseRegister(id, { repaint = true } = {}) {
  const all = station.registers?.length ? station.registers : station.register ? [station.register] : [];
  register = all.find((r) => r.id === id) ?? all[0] ?? null;
  schema = register ? fromStationApi({ station: { id: station.id }, register: resolveChoices(register) }) : null;
  try { sessionStorage.setItem(`gawah.register.${stationId}`, register?.id ?? ""); } catch { /* ignore */ }
  if (live) dropLive(); // the Live session is tied to one register
  draft = null; heardText = ""; heardNow = ""; replyNow = ""; photoId = null; witness?.drop?.("changed");
  if (repaint) paintStation();
}

function paintStation() {
  $("station-name").textContent = language === "en" ? station.name : (station.name_hi || station.name);
  const bits = [language === "en" ? (station.name_hi || "") : station.name, register ? (language === "en" ? register.name_en : register.name_hi) : null, worker]
    .filter((x) => x && x !== (language === "en" ? station.name : station.name_hi || station.name));
  $("station-sub").textContent = bits.join(" · ");
  const all = station.registers ?? [];
  const box = $("registers");
  box.hidden = all.length < 2;
  box.replaceChildren(...(all.length < 2 ? [] : all.map((r) => {
    const b = el("button", "btn wk-reg", language === "en" ? r.name_en : (r.name_hi || r.name_en));
    b.type = "button";
    b.setAttribute("aria-pressed", String(r.id === register?.id));
    b.addEventListener("click", () => chooseRegister(r.id));
    return b;
  })));
  const dial = hasDialField(register);
  $("dial-photo").disabled = !dial;
  $("dial-photo").title = dial ? "" : pair("photo_na").join(" · ");
  witness?.refresh();
}

function showProblem(key, retry = false) {
  const box = $("load-msg");
  box.hidden = false;
  box.removeAttribute("data-t");
  box.textContent = pair(key).join(" · ");
  if (retry) {
    const b = el("button", "btn btn--primary", "↻");
    b.type = "button";
    b.addEventListener("click", () => location.reload());
    box.append(" ", b);
  }
}

async function loadStation() {
  const cacheKey = `gawah.station.${stationId}`;
  let data = null;
  try {
    const r = await fetch(`/api/stations/${encodeURIComponent(stationId)}`, { credentials: "same-origin" });
    if (r.status === 404) { try { store?.removeItem(cacheKey); } catch { /* ignore */ } showProblem("not_found"); return false; }
    if (!r.ok) throw new Error(String(r.status));
    data = await r.json();
    remember(cacheKey, JSON.stringify(data));
  } catch {
    try { data = JSON.parse(recall(cacheKey) ?? "null"); } catch { data = null; }
  }
  if (!data) { showProblem("load_failed", true); return false; }
  station = data;
  let wanted = null;
  try { wanted = new URLSearchParams(location.search).get("register") || sessionStorage.getItem(`gawah.register.${stationId}`); } catch { /* ignore */ }
  chooseRegister(wanted, { repaint: false });
  remember(LAST_STATION_KEY, stationId);
  return true;
}

async function loadContext() {
  try {
    const me = await (await fetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" })).json();
    worker = me.user?.name ?? null;
  } catch { /* offline: no name */ }
  try {
    const config = await (await fetch("/api/config")).json();
    const code = speechCode();
    liveConfig = { configured: Boolean(config.engines?.live?.configured), code,
      labels: config.languages?.find((l) => l.code === code)?.labels ?? null };
  } catch { /* the mic stays off; manual entry still works */ }
}

// ---------- wiring ----------
function wire() {
  const mic = $("mic");
  mic.addEventListener("pointerdown", pressMic);
  for (const name of ["pointerup", "pointercancel", "lostpointercapture"]) mic.addEventListener(name, releaseMic);
  mic.addEventListener("contextmenu", (e) => e.preventDefault());
  mic.addEventListener("keydown", (e) => { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); pressMic(e); } });
  mic.addEventListener("keyup", (e) => { if (e.key === " " || e.key === "Enter") releaseMic(); });
  $("yes").addEventListener("click", () => answer(true));
  $("no").addEventListener("click", () => answer(false));
  $("manual-open").addEventListener("click", () => openManual());
  $("dial-photo").addEventListener("click", () => playPrompt("photo_lijiye"));
  $("scan-open").addEventListener("click", openScan);
  $("scan-cancel").addEventListener("click", stopScan);
  $("scan-dialog").addEventListener("close", () => { scanning = false; scanStream?.getTracks().forEach((t) => t.stop()); scanStream = null; });
  $("net").addEventListener("click", () => { if (queued.length) $("unsent-dialog").showModal(); });
  $("unsent-close").addEventListener("click", () => $("unsent-dialog").close());
  $("unsent-retry").addEventListener("click", () => outbox?.flush({ force: true }));
  $("lang-toggle").addEventListener("click", () => {
    language = otherLanguage(language);
    remember(LANG_KEY, language);
    paintAll();
  });
  window.addEventListener("online", () => { online = true; paintConnection(); reachability.check(); });
  window.addEventListener("offline", () => { online = false; paintConnection(); });
}

function paintAll() {
  paintStatic();
  paintConnection();
  paintBranding();
  if (station) paintStation();
  paintHeard();
  if (liveConfig.configured && canCapture()) setMic($("mic").dataset.state === "disabled" ? "idle" : $("mic").dataset.state);
  else setMicAvailability();
}

async function main() {
  paintStatic();
  wire();
  if (!stationId) { showProblem("not_found"); return; }
  reachability.start();
  await Promise.all([loadContext(), loadPrompts(), startOutbox(), loadBranding()]);
  if (!(await loadStation())) return;
  witness = createWitness({
    getContext: () => ({ spoken_c: null, enabled: hasDialField(register) && online, engine: "live", station_id: stationId, field: dialFieldKey(register) }),
    run: (fn) => fn().catch(() => {}),
    onUploaded(data) {
      photoId = data.witness_id;
      live?.witness(photoId);
    },
  });
  manual = createManual({ dialog: $("manual-dialog"), getStation: () => station, getSchema: () => schema, onSubmit: saveManual });
  $("load-msg").hidden = true;
  $("app").hidden = false;
  paintAll();
  setMicAvailability();
  refreshCount();
  if ("serviceWorker" in navigator && globalThis.isSecureContext) navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
}

main();
