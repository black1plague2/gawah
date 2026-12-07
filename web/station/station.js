// Operator screen (PRD 5.1): the state machine, hold-to-speak, the read-back, the value boxes,
// the yes and no buttons, the engine badge and the tester panel.
// Modes: idle, readback, asking, confirm, saved. Listening and busy are flags on top of a mode,
// so an answer spoken at read-back still knows it is an answer.
import {
  sketchBox, sketchCircle, sketchLoop, sketchSwash, sketchStrike, sketchTick, sketchArrow, drawOn, icon, reducedMotion,
} from "/shared/instrument.js";
import * as speech from "/station/speech.js";
import { createLive, canCapture } from "/station/live.js";
import { createWitness } from "/station/witness.js";
import { createCamera } from "/station/camera.js";
import { createOffline } from "/station/offline.js";
import { createManual } from "/station/manual.js";
import { productionRegister, summarise } from "/station/register-schema.js";

const FIELDS = ["batch_no", "machine", "temperature_c", "rejects"];
const LABELS = { batch_no: "Batch", machine: "Machine", temperature_c: "Temp °C", rejects: "Rejects" };
const LABELS_HI = { batch_no: "बैच", machine: "मशीन", temperature_c: "तापमान", rejects: "रिजेक्ट" }; // Devanagari first, English gloss under
const ICONS = { batch_no: "batch", machine: "machine", temperature_c: "temperature", rejects: "rejects" };
const LANG_KEY = "bolo.lang"; // localStorage: the language last chosen on this device
const SHORT_PRESS_MS = 500;
const SAVED_MS = 2500;
const BOIL_MS = 135;

const $ = (id) => document.getElementById(id);
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}
// Language tag for text on screen: the pack's own script when it is native, "-Latn" for romanised Hindi.
const textLang = () => engine === "live" || lang.code === "en" ? lang.code : `${lang.code}-Latn`;
let srTimer = 0;
// The transcript types word by word and is not a live region; the finished line is announced once.
function announceTranscript() {
  clearTimeout(srTimer);
  srTimer = setTimeout(() => { $("sr-transcript").textContent = $("transcript").textContent; }, 1200);
}
const announceState = (text) => { $("sr-state").textContent = text; };
const wait = (ms) => new Promise((r) => setTimeout(r, reducedMotion() ? 0 : ms));

let station, prompts, languages, lang; // lang: the selected entry of config.languages; prompts: its prompts
let userPicked = false, liveConfigured = false;
let ready = false, liveSeen = false, liveFailed = false;
let engine = "browser", live, engineSelect, liveInput = "", liveOutput = "";
let witness, camera, dialVideo = false;
let reconnectPhoto = false;
let offline, manual; // bad-internet outbox and the manual entry form (see offline.js, manual.js)
let stopClip = () => {};
const st = {
  mode: "loading", res: null, utterances: [], source: null, audioUrl: null, unclear: 0,
  busy: false, listening: false, micOk: false, gen: 0,
  loop: null, savedTimer: 0, arrow: null, press: null, boil: 0,
};
const boxes = {}; // field -> { wrap, box, labelText, heard, value, note, swash, strike }
const sampleButtons = [];
let knownSamples = [];
const langButtons = [];

// ---------- server ----------
async function api(path, body) {
  const opts = body === undefined ? {} : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.message || `HTTP ${r.status}`), { status: r.status });
  return data;
}
const parse = (text, draft = null, expect = null) => api("/api/parse", { station_id: station.id, text, draft, expect, lang: lang.code });

async function busy(fn) {
  st.busy = true;
  $("error").hidden = true; // a note from an earlier failed call must not outlive the next attempt
  renderControls();
  try {
    await fn();
  } catch (err) {
    showError(err);
  } finally {
    st.busy = false;
    renderControls();
  }
}

// ---------- voice ----------
async function say(p) {
  if (engine === "live") return; // The on-screen tool read-back is authoritative; speech is best effort.
  const spoken = await speech.speak(p.text, lang.locale);
  $("voice-note").hidden = spoken;
}

const displaySay = (say) => engine === "live" ? (say.text || say.hi || say.roman) : say.roman;

// ---------- building the page ----------
function buildBoxes() {
  for (const f of FIELDS) {
    const wrap = el("div", "field");
    const box = el("div", "value-box");
    box.id = `box-${f}`;
    const label = el("span", "label");
    const labelText = el("span", "label-text");
    label.append(icon(ICONS[f]), labelText);
    const heard = el("span", "heard write");
    heard.hidden = true;
    const value = el("span", "value write");
    value.id = `val-${f}`;
    box.append(label, heard, value);
    const note = el("p", "field-note");
    wrap.append(box, note);
    $("values").append(wrap);
    boxes[f] = { wrap, box, labelText, heard, value, note, swash: null, strike: null, field: f };
    setLabel(boxes[f], display(f, null));
  }
}

function buildEngine(config) {
  const e = $("engine");
  const label = el("label", "engine-badge", "Speech engine: ");
  engineSelect = el("select");
  engineSelect.id = "engine-select";
  label.htmlFor = engineSelect.id;
  for (const [value, name] of [["browser", "Browser"], ["live", "Gemini Live"]]) {
    const option = el("option", null, name);
    option.value = value;
    option.disabled = value === "live" && !config.engines?.live?.configured;
    engineSelect.append(option);
  }
  engineSelect.addEventListener("change", () => {
    userPicked = true;
    liveFailed = false;
    const photo = engineSelect.value === "live" && reconnectPhoto ? witness?.fields().witness_id : null;
    setEngine(engineSelect.value);
    toIdle({ keepWitness: Boolean(photo) });
    if (photo) live.witness(photo);
    reconnectPhoto = false;
  });
  label.append(engineSelect);
  e.append(label);
  sketchBox(e, { fill: "marker-1", shadow: false });
  liveConfigured = Boolean(config.engines?.live?.configured);
  dialVideo = Boolean(config.engines?.live?.video);
  setEngine(config.engines?.live?.configured ? "live" : "browser");
}

function setEngine(value) {
  stopClip();
  live?.close();
  speech.stopSpeaking();
  liveInput = liveOutput = "";
  engine = engineSelect.value = value;
  liveSeen = false;
  liveFailed = value !== "live" && liveFailed && !userPicked;
  live = value === "live" ? createLive({
    station: station.id, language: lang.code,
    onAudio() { stopClip(); speech.stopSpeaking(); },
    onMessage(message) {
      liveSeen = true;
      renderStatus();
      if (message.type === "transcript_in") {
        liveInput += message.text;
        writeWords(liveInput);
        if (message.finished) liveInput = "";
      } else if (message.type === "transcript_out") {
        liveOutput += message.text;
        $("live-reply").textContent = liveOutput;
        $("live-reply").lang = lang.code;
        $("live-reply").hidden = !$("prompt").hidden || st.mode === "saved"; // no second copy beside a read-back, none after a save
        $("mic").dataset.state = message.finished ? "idle" : "speaking";
        if (message.finished) liveOutput = "";
      } else if (message.type === "draft") {
        route(message);
      } else if (message.type === "saved") {
        paintBoxes(message.row);
        showSaved(message.row?.batch_no);
      } else if (message.type === "flag") {
        showReply(message.message, true);
      } else if (message.type === "error" && message.error === "invalid_witness") {
        witness.reset();
        $("witness-message").textContent = "This photo was already used or has expired. Take a new photo.";
        $("witness-message").hidden = false;
      } else if (message.type === "tool" && message.name === "log_downtime") {
        showDowntime(message.result);
      } else if (message.type === "tool" && message.name === "save_record" && message.result?.minutes != null && message.result?.id != null) {
        const d = { ...st.res?.fields, ...message.result };
        showSaved(null, { machine: d.machine, minutes: d.minutes, reason: d.reason_code }); // a saved stoppage has no batch number; the server sends no separate "saved" message for it
      } else if (message.type === "tool" && message.result.status === "discarded") {
        toIdle({ dropped: "discarded" });
      }
    },
    onFallback(message) {
      liveFailed = true;
      reconnectPhoto = Boolean(witness?.fields().witness_id);
      setEngine("browser");
      toIdle({ keepWitness: reconnectPhoto }); // A server draft cannot become an unguarded HTTP save.
      $("error").textContent = message;
      $("error").hidden = false;
      $("tester").open = true;
      openManual("Gemini Live नहीं चला। यहाँ हाथ से भरें। · Gemini Live stopped. Fill the record in here.");
    },
  }) : null;
  camera?.refresh();
  $("live-reply").hidden = true;
  renderMic();
}

// One button per language pack, each in its own script. The selected one carries a tick and a
// yellow fill (never colour alone) and aria-pressed.
function buildLangs() {
  for (const l of languages) {
    const b = el("button", "btn lang");
    b.type = "button";
    b.dataset.code = l.code;
    const name = el("span", null, l.name);
    name.lang = l.code;
    b.append(icon("tick"), name);
    if (l.status === "beta") b.append(el("span", "beta", "beta"));
    b.addEventListener("click", () => setLang(l.code));
    $("langs").append(b);
    langButtons.push(b);
  }
}

// Plain links to the other stations. A tester keeps the tester panel open on the next station.
function buildStations(stations, tester) {
  for (const s of stations) {
    if (s.id === station.id) continue;
    const a = el("a", "note", `Switch to ${s.name}`);
    a.href = `/operator?station=${encodeURIComponent(s.id)}${tester ? "&tester=1" : ""}`;
    $("stations").append(a);
  }
}

function buildSamples(samples) {
  knownSamples = samples;
  for (const s of samples) {
    const b = el("button", "btn sample");
    b.type = "button";
    b.dataset.when = s.when;
    b.dataset.lang = s.lang ?? "hi"; // the samples outside a language pack are the Hindi ones
    b.append(el("span", null, s.label), el("span", "note", s.audio_url ? "Sample clip (computer voice)" : "Sample sentence, no recording"));
    b.addEventListener("click", () => { $("samples-dialog").close(); runSample(s); });
    $("samples").append(b);
    sampleButtons.push(b);
    sketchBox(b, { shadow: false });
  }
}

// ---------- rendering ----------
function setMode(mode) {
  st.mode = mode;
  document.body.dataset.state = mode;
  renderControls();
}

const whenKey = () => (st.mode === "idle" ? "idle" : st.mode === "asking" ? `ask:${st.res.ask}` : null);

function renderControls() {
  const locked = st.busy || st.listening;
  if (engineSelect) engineSelect.disabled = locked;
  $("yesno").hidden = !(st.mode === "readback" || st.mode === "confirm");
  $("yes").disabled = locked || Boolean(witness?.blocking());
  $("no").disabled = locked;
  const key = whenKey();
  for (const b of sampleButtons) {
    b.hidden = b.dataset.when !== key || b.dataset.lang !== lang.code;
    b.disabled = locked;
  }
  for (const b of langButtons) b.disabled = locked;
  $("typed").disabled = $("send").disabled = locked || st.mode === "saved" || st.mode === "loading";
  document.body.dataset.listening = st.listening ? "yes" : "no";
  $("mic").setAttribute("aria-pressed", String(st.listening));
  $("mic").setAttribute("aria-busy", String(st.busy));
  const micState = st.listening ? "listening" : st.busy ? "thinking" : "idle";
  if ($("mic").dataset.state !== micState && micState !== "idle") announceState(micState === "listening" ? "Listening" : "Thinking");
  $("mic").dataset.state = micState;
  renderStatus();
  witness?.refresh();
  camera?.refresh();
}

function renderMic(ok = engine === "live" ? canCapture() : speech.canListen()) {
  st.micOk = ok;
  $("mic").disabled = !st.micOk;
  const hi = lang.code === "hi"; // Devanagari first; the pack's Roman wording stays as the gloss
  const title = $("mic-label");
  title.textContent = st.micOk ? (hi ? "बोलने के लिए दबाएँ" : lang.labels.mic) : (hi ? "माइक नहीं चल रहा" : lang.labels.mic_unavailable);
  title.lang = hi ? "hi" : textLang();
  renderStatus();
  sketchCircle($("mic-disc"), { fill: st.micOk ? "yellow" : "marker-1" });
}

// One line under the mic title saying why the mic is as it is, and the engine badge in the header.
// live.js connects when the worker first speaks or types, so "connecting" is shown while that first call is in flight.
function renderStatus() {
  const hi = lang.code === "hi";
  const connecting = engine === "live" && !liveSeen && !liveFailed && (st.busy || st.listening || !ready);
  let note;
  if (!st.micOk) note = engine === "live" && !canCapture() ? "Mic needs a secure page. Use a sample or type below" : "Use a sample or type below";
  else if (connecting) note = "Connecting to Gemini Live…";
  else note = hi ? `${lang.labels.mic} · hold and speak` : "hold and speak";
  $("mic-note").textContent = note;
  const badge = $("live-badge");
  if (!ready) return;
  const configured = liveConfigured;
  badge.hidden = !configured;
  if (!configured) return;
  const state = liveFailed ? "offline" : engine !== "live" ? "offline" : connecting ? "connecting" : liveSeen ? "connected" : "ready";
  badge.dataset.state = state;
  badge.className = `chip ${state === "connected" || state === "ready" ? "chip--seal" : state === "connecting" ? "chip--warn" : "chip--danger"}`;
  badge.textContent = `Gemini Live · ${state === "connected" ? "on" : state === "ready" ? "ready" : state === "connecting" ? "connecting…" : "offline"}`;
}

// Haan / Nahi buttons: Devanagari word with a mark first, the pack's Roman word as a small gloss under it.
function setYesNo(node, roman, mark, devanagari) {
  const hi = lang.code === "hi";
  const main = el("span", "yn-main", `${hi ? devanagari : roman} `);
  main.lang = hi ? "hi" : textLang();
  const tick = el("span", "yn-mark", mark);
  tick.setAttribute("aria-hidden", "true");
  main.append(tick);
  node.replaceChildren(main);
  if (hi) {
    const gloss = el("small", "yn-gloss", roman);
    gloss.lang = "en";
    node.append(gloss);
  }
}

// Everything on the screen that is written in the selected language.
function renderLang() {
  for (const b of langButtons) {
    const on = b.dataset.code === lang.code;
    b.setAttribute("aria-pressed", String(on));
    b.classList.toggle("on", on);
    sketchBox(b, { fill: on ? "yellow" : "paper", shadow: false });
  }
  setYesNo($("yes-label"), lang.labels.yes, "✓", "हाँ");
  setYesNo($("no-label"), lang.labels.no, "✗", "नहीं");
  $("saved-text").textContent = prompts.saved.roman;
  $("saved-text").lang = textLang();
  $("voice-note").textContent = `${lang.name_en} voice not available on this device`;
  $("voice-note").hidden = true;
  $("tester-summary").textContent = `Samples in ${lang.name_en}`;
  $("language-open").textContent = lang.name;
}

function setLang(code) {
  if (st.busy || st.listening || code === lang.code) return;
  lang = languages.find((l) => l.code === code);
  prompts = lang.prompts;
  try {
    localStorage.setItem(LANG_KEY, code);
  } catch { /* storage refused: the choice lasts until the page is reloaded */ }
  speech.stopSpeaking();
  setEngine(engine); // A new language starts a fresh server conversation.
  renderLang();
  renderMic(st.micOk);
  toIdle(); // a row half said in the old language is dropped
}

// The machine is shown as its number, large, with its type as the label (design contract: 56 px values).
function display(f, v) {
  if (v == null) return { value: "", label: LABELS[f] };
  if (f === "machine") {
    const m = station.machines.find((x) => x.name === v);
    if (m) return { value: String(m.number), label: v.replace(/\s*\d+$/, ""), own: true };
  }
  return { value: String(v), label: LABELS[f] };
}

// The slot label: Devanagari first with the English as a small line under it. A machine's own name stays alone.
function setLabel(b, d) {
  if (d.own || lang?.code === "en") return b.labelText.replaceChildren(d.label);
  const main = el("span", "label-main", LABELS_HI[b.field]);
  main.lang = "hi";
  const gloss = el("small", "label-gloss", d.label);
  gloss.lang = "en";
  b.labelText.replaceChildren(main, gloss);
}

function paintBoxes(fields, problems = []) {
  for (const f of FIELDS) {
    const b = boxes[f];
    const v = fields?.[f] ?? null;
    b.swash?.remove();
    b.strike?.remove();
    b.swash = b.strike = null;
    const d = display(f, v);
    b.box.dataset.state = v == null ? "empty" : "drafted";
    b.value.textContent = d.value;
    setLabel(b, d);
    b.heard.hidden = true;
    b.note.hidden = false;
    b.note.replaceChildren();
    sketchBox(b.box, { fill: v == null ? "marker-1" : "paper" });
  }
  for (const p of problems) {
    if (p.reason !== "impossible") continue;
    const s = el("span", "struck write");
    s.append(el("span", "sr-only", "Not possible: "), String(p.value));
    boxes[p.field].note.append(s);
    sketchStrike(s);
  }
}

const fill = (template, values) => template.replace(/\{(\w+)\}/g, (_, k) => values[k]);

function noteFlags(flags) {
  const t = station.limits.temperature_c;
  const r = station.limits.rejects;
  if (flags.temp_out_of_limit) {
    boxes.temperature_c.box.dataset.state = "limit";
    boxes.temperature_c.note.append(el("span", "warn write", fill(lang.labels.temp_limit, t)));
  }
  if (flags.rejects_over_limit) {
    boxes.rejects.box.dataset.state = "limit";
    boxes.rejects.note.append(el("span", "warn write", fill(lang.labels.rejects_limit, r)));
  }
}

const freshOf = (fields, before) => new Set(FIELDS.filter((f) => fields[f] != null && fields[f] !== before?.[f]));

// Draws the listed boxes on left to right; then each value just captured gets a yellow swash and
// the box's note (a flag or a crossed-out value) is written under it.
function drawFields(list, fresh) {
  const gen = st.gen;
  list.forEach((f, i) => {
    const b = boxes[f];
    b.note.hidden = !reducedMotion();
    drawOn(b.box, { delay: i * 350 }).then(() => {
      if (gen !== st.gen) return;
      if (fresh.has(f)) {
        b.swash = sketchSwash(b.value);
        drawOn(b.value);
      }
      b.note.hidden = false;
      drawOn(b.note);
    });
  });
}

function setPrompt(text) {
  $("prompt").textContent = text;
  $("prompt").lang = textLang();
  $("prompt").hidden = !text;
  if (text) { $("live-reply").hidden = true; drawOn($("prompt-wrap")); } // the Live reply repeats the read-back
}

function showReply(text, bad) {
  const r = $("reply");
  r.lang = textLang();
  r.replaceChildren();
  r.classList.toggle("bad", bad);
  if (bad) r.append(icon("cross"));
  r.append(el("span", null, text));
  r.hidden = false;
  drawOn($("reply-wrap"));
}

function clearMessages() {
  $("reply").hidden = true;
  $("error").hidden = true;
}

function showError(err) {
  $("error").textContent = err.status ? `Server said: ${err.message}` : "Could not reach the server. Try again.";
  $("error").hidden = false;
  if (!err.status) openManual("सर्वर तक नहीं पहुँचे। यहाँ हाथ से भरें, नेट आने पर भेजा जाएगा। · No signal. Fill the record in here; it is sent when the signal is back.");
}

// Manual entry opens by itself when the mic or Live fails, and from its own button at any time.
// A half-said voice draft is carried over so nothing the worker already said is lost.
function openManual(reason = null) {
  if (!manual || manual.isOpen()) return;
  manual.open({ reason, prefill: st.res?.fields ?? null });
}

// One record, made by voice or by hand: saved on the phone first, then sent. sent=false means it is
// kept on the phone and goes by itself when the signal is back. A refusal by the server (bad value)
// throws, as it always did, so the worker can fix it.
async function submitRecord(payload, { endpoint = "/api/rows", summary } = {}) {
  if (!offline) {
    await api(endpoint, payload);
    return { sent: true };
  }
  return offline.submit(payload, { endpoint, summary });
}

async function saveManual({ payload, values, schema }) {
  const { sent } = await submitRecord(payload, { endpoint: schema.endpoint, summary: summarise(schema, values) });
  toIdle();
  paintBoxes(values);
  showSaved(values.batch_no, null, { queued: !sent });
}

// ---------- transcript ----------
function showExample() {
  // A station with its own example (a Hindi sentence) shows it in every language: the pack's example names the oven.
  const chip = el("span", "example-chip");
  const tag = el("span", "example-tag", "Example: ");
  tag.lang = "en";
  chip.append(tag, el("span", "example-text", station.example ?? lang.labels.example));
  $("transcript").replaceChildren(chip);
}

// A new utterance from any source: leave the saved screen at once, stop the read-back voice, and
// start a fresh transcript line where earlier utterances of this row stay as plain text.
function beginUtterance() {
  if (st.mode === "saved") toIdle();
  speech.stopSpeaking();
  liveInput = liveOutput = "";
  clearMessages();
  const t = $("transcript");
  t.replaceChildren();
  if (st.utterances.length) t.append(el("span", "prev", `${st.utterances.join(" / ")} /`));
}

// Words appear as they are reported, each with a yellow swash (the operator's voice).
function writeWords(text) {
  const t = $("transcript");
  t.lang = lang.code;
  announceTranscript();
  const words = text.split(/\s+/).filter(Boolean);
  const spans = [...t.querySelectorAll(".word")];
  words.forEach((w, i) => {
    let s = spans[i];
    if (s && s.dataset.word === w) return;
    if (!s) {
      s = el("span", "word");
      t.append(" ", s); // the space keeps words apart for screen readers; flex layout ignores it
    }
    s._swash?.remove();
    s.dataset.word = w;
    s.textContent = w;
    s._swash = sketchSwash(s);
    drawOn(s);
  });
  spans.slice(words.length).forEach((s) => s.remove());
}

async function typeWords(text) {
  const words = text.split(/\s+/).filter(Boolean);
  for (let i = 1; i <= words.length; i += 1) {
    writeWords(words.slice(0, i).join(" "));
    await wait(260);
  }
}

function strikeWords() {
  for (const s of $("transcript").querySelectorAll(".word")) {
    s._swash?.remove();
    s._swash = null;
    sketchStrike(s);
    drawOn(s);
  }
}

// ---------- arrow to the box being asked for ----------
function pointAt(f) {
  clearArrow();
  const b = boxes[f];
  const from = el("span", "arrow-from");
  const to = el("span", "arrow-to");
  b.wrap.append(from);
  b.box.append(to);
  const handle = sketchArrow(from, to);
  st.arrow = { handle, from, to };
  drawOn(handle.svg);
}

function clearArrow() {
  if (!st.arrow) return;
  st.arrow.handle.remove();
  st.arrow.from.remove();
  st.arrow.to.remove();
  st.arrow = null;
}

// ---------- states ----------
function toIdle({ keepTranscript = false, keepWitness = false, dropped = null } = {}) {
  st.gen += 1;
  clearTimeout(st.savedTimer);
  clearArrow();
  st.loop?.remove();
  Object.assign(st, { loop: null, res: null, utterances: [], source: null, audioUrl: null, unclear: 0 });
  if (!keepWitness) { witness?.reset(); reconnectPhoto = false; }
  camera?.close();
  paintBoxes(null);
  setPrompt("");
  $("live-reply").hidden = true;
  clearMessages();
  $("saved").hidden = true;
  $("values").parentElement?.classList.remove("saved-flash");
  if (!keepTranscript) showExample();
  setMode("idle");
  if (keepWitness) $("witness-message").hidden = true;
}

function focusIfLost(id) {
  if (!document.activeElement || document.activeElement === document.body) $(id).focus();
}

function showReadback(res, before) {
  st.gen += 1;
  clearArrow();
  st.unclear = 0;
  setMode("readback");
  paintBoxes(res.fields, res.problems);
  noteFlags(res.flags);
  setPrompt(displaySay(res.say));
  say(res.say);
  drawFields(FIELDS, freshOf(res.fields, before));
  focusIfLost("yes");
  $("yesno").scrollIntoView({ block: "nearest" });
}

// A downtime draft from the Live tool: no batch fields to paint, but the read-back gets the same Haan / Nahi buttons.
function showDowntime(res) {
  if (res.status !== "complete") return; // the questions (which machine, how long, why) are spoken and shown as the reply
  st.gen += 1;
  clearArrow();
  st.unclear = 0;
  st.res = res;
  setMode("readback");
  setPrompt(displaySay(res.say));
  say(res.say);
  focusIfLost("yes");
}

function showAsking(res, before) {
  st.gen += 1;
  setMode("asking");
  const fresh = freshOf(res.fields, before);
  paintBoxes(res.fields, res.problems);
  setPrompt(displaySay(res.say));
  say(res.say);
  pointAt(res.ask);
  drawFields(FIELDS.filter((f) => fresh.has(f) || res.problems.some((p) => p.field === f)), fresh);
  focusIfLost(st.micOk ? "mic" : "typed");
}

function showConfirm(res, before) {
  st.gen += 1;
  clearArrow();
  st.unclear = 0;
  setMode("confirm");
  paintBoxes(res.fields, res.problems);
  const b = boxes.machine;
  const heard = res.problems.find((p) => p.field === "machine")?.value;
  if (heard != null) {
    b.heard.textContent = heard;
    b.heard.hidden = false;
    b.strike = sketchStrike(b.heard);
  }
  const d = display("machine", res.suggest?.value ?? null);
  b.value.textContent = d.value;
  setLabel(b, d);
  sketchBox(b.box, { fill: "paper" });
  setPrompt(displaySay(res.say));
  say(res.say);
  drawFields(FIELDS, freshOf(res.fields, before));
  focusIfLost("yes");
}

// not_understood and no_speech: the heard words are crossed out, the reply is written in red pen.
function showMisheard(reply) {
  toIdle({ keepTranscript: true });
  strikeWords();
  showReply(displaySay(reply), true);
  say(reply);
}

// The words are in another script than the selected language's, so nothing was read. The language
// buttons come into view; a question that is open stays open.
function wrongLanguage(res) {
  if (!$("language-dialog").open) $("language-dialog").showModal();
  if (st.mode === "idle") return showMisheard(res.say);
  strikeWords();
  showReply(res.say.roman, true);
  say(res.say);
}

function showSaved(batchNo, downtime = null, { queued = false } = {}) {
  reconnectPhoto = false;
  witness?.endRecord("saved");
  camera?.close();
  st.gen += 1;
  const gen = st.gen;
  clearArrow();
  setMode("saved");
  setPrompt("");
  $("live-reply").hidden = true;
  st.loop = sketchLoop($("values"));
  sketchTick($("tick"));
  $("saved").hidden = false;
  flashSaved();
  const stamp = new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  if (downtime) {
    const parts = [downtime.machine, downtime.minutes != null ? `${downtime.minutes} min` : null, downtime.reason].filter(Boolean);
    $("saved-text").textContent = `Downtime saved${parts.length ? ` · ${parts.join(", ")}` : ""}`;
  } else $("saved-text").textContent = queued ? "फ़ोन में सेव हुआ, अभी भेजा नहीं गया · Saved on this phone, not sent yet" : prompts.saved.roman;
  $("last-saved").textContent = downtime ? `Last saved: downtime · ${stamp}` : batchNo == null ? `Last saved: ${stamp}` : `Last saved${queued ? " on phone, not sent yet" : ""}: batch ${batchNo} · ${stamp}`;
  $("last-saved").hidden = false;
  announceState(queued ? "Saved on this phone, not sent yet" : batchNo == null ? "Saved" : `Saved. Batch ${batchNo}`);
  $("dash-link").hidden = false; // stays after the return to idle, so a tester can still follow it
  say(prompts.saved);
  Promise.all([
    Promise.resolve(),
    drawOn($("saved"), { delay: 450 }),
  ]).then(() => {
    if (gen === st.gen) st.savedTimer = setTimeout(() => toIdle(), SAVED_MS);
  });
}

// A short seal-green cue on the saved values, plus a buzz where the phone has one. The outline stays while
// the saved screen shows, so reduced-motion users (no animation) still get it.
function flashSaved() {
  const wrap = $("values").parentElement;
  if (wrap) {
    wrap.classList.remove("saved-flash");
    void wrap.offsetWidth;
    wrap.classList.add("saved-flash");
  }
  if (typeof navigator !== "undefined") if (navigator.userActivation?.hasBeenActive) navigator.vibrate?.(60);
}

function discard() {
  reportAttempt("discarded"); // p7
  toIdle({ dropped: "discarded" });
  showReply(prompts.retry.roman, false);
  say(prompts.retry);
}

function unclear() {
  st.unclear += 1;
  if (st.unclear >= 2) return discard();
  setPrompt(prompts.unclear_confirm.roman);
  say(prompts.unclear_confirm);
}

function route(res) {
  const before = st.res?.fields;
  st.res = res;
  if (res.status === "complete") return showReadback(res, before);
  if (res.status === "need_field") return showAsking(res, before);
  if (res.status === "confirm_machine") return showConfirm(res, before);
  return showMisheard(res.say);
}

// ---------- input from any source ----------
async function handleText(text, source, audioUrl = null) {
  if (engine === "live") return live.text(text);
  if (st.mode === "readback" || st.mode === "confirm") {
    const { answer } = await api("/api/confirm", { text, lang: lang.code });
    return answerWith(answer);
  }
  const asking = st.mode === "asking";
  const res = await parse(text, asking ? st.res.fields : null, asking ? st.res.ask : null);
  if (res.hint === "wrong_language") return wrongLanguage(res);
  if (text && !st.utterances.length) Object.assign(st, { source, audioUrl, answers: 0 }); // p7: answers
  if (text) st.utterances.push(text);
  route(res);
}

async function answerWith(answer) {
  if (engine === "live") return live.text(answer === "yes" ? lang.labels.yes : answer === "no" ? lang.labels.no : answer);
  st.answers += 1; // p7: every yes, no or unclear in this attempt
  if (answer === "unclear") return unclear();
  if (st.mode === "confirm") {
    const fields = { ...st.res.fields };
    if (answer === "yes") fields.machine = st.res.suggest.value;
    return route(await parse("", fields, null));
  }
  if (answer === "no") return discard();
  const { sent } = await submitRecord({
    station_id: station.id, ...st.res.fields,
    ...witness.fields(),
    transcript: st.utterances.join(" / "), source: st.source, audio_url: st.audioUrl,
  }, { summary: summarise(productionRegister(station), st.res.fields) });
  reportAttempt("saved"); // p7
  showSaved(st.res?.fields?.batch_no, null, { queued: !sent });
}

// p7: one event per finished attempt, for the first-try figure. First try = one utterance and one answer (the "haan"):
// no follow-up question, no machine check, no "nahi", no unclear answer. Fire and forget: never blocks or undoes a save.
function reportAttempt(kind) {
  const firstTry = kind === "saved" && st.utterances.length === 1 && st.answers === 1;
  fetch("/api/events", {
    method: "POST", keepalive: true, headers: { "content-type": "application/json" },
    body: JSON.stringify({ kind, first_try: firstTry, engine: st.source?.replace("mic_", ""), lang: lang.locale, station_id: station.id }),
  }).catch(() => {});
}

function playClip(url) {
  stopClip();
  live?.flush();
  speech.stopSpeaking();
  if (!url) return Promise.resolve();
  const audio = new Audio(url);
  return new Promise((resolve) => {
    const done = () => {
      clearTimeout(cap);
      audio.pause();
      if (stopClip === done) stopClip = () => {};
      resolve();
    };
    stopClip = done;
    const cap = setTimeout(done, 15000);
    audio.addEventListener("ended", done, { once: true });
    audio.addEventListener("error", done, { once: true });
    audio.play().catch(done); // a missing clip must not block the sample: its transcript is still used
  });
}

function runSample(s) {
  if (st.busy || st.listening) return;
  busy(async () => {
    beginUtterance();
    const sampleLive = engine === "live" ? live : null;
    const clip = playClip(s.audio_url);
    if (sampleLive) {
      const streamed = async () => {
        try {
          if (!s.audio_url) throw new Error("No sample recording");
          await sampleLive.speakClip(s.audio_url);
        } catch {
          // Only fetch/decode failures reject; never replay text after a
          // transport failure or a deliberate switch to another conversation.
          if (live === sampleLive) await sampleLive.text(s.text);
        }
      };
      await Promise.all([typeWords(s.text), clip, streamed()]);
      return;
    }
    await typeWords(s.text);
    await clip;
    await handleText(s.text, "sample", s.audio_url);
  });
}

function sendTyped(e) {
  e.preventDefault();
  const text = $("typed").value.trim();
  if (!text || st.busy || st.listening) return;
  $("typed").value = "";
  busy(async () => {
    beginUtterance();
    writeWords(text);
    await handleText(text, "typed");
  });
}

// ---------- hold to speak ----------
function startBoil() {
  const ring = $("mic-ring");
  ring.hidden = false;
  const draw = () => sketchCircle(ring, { fill: "paper", shadow: false, seed: 1 + Math.floor(Math.random() * 2e6) });
  draw();
  if (!reducedMotion()) st.boil = setInterval(draw, BOIL_MS);
}

function stopBoil() {
  clearInterval(st.boil);
  $("mic-ring").hidden = true;
}

function pressStart() {
  if (st.press || st.busy || !st.micOk || st.mode === "loading") return;
  beginUtterance();
  let ctl;
  try {
    ctl = engine === "live" ? live.listen() : speech.listen(writeWords, lang.locale);
  } catch {
    return micUnavailable();
  }
  const press = { t0: performance.now(), ctl, cancelled: false };
  st.press = press;
  st.listening = true;
  renderControls();
  startBoil();
  ctl.done.then((result) => heard(press, result));
}

function pressEnd() {
  const press = st.press;
  if (!press || press.released) return;
  press.released = true;
  if (engine !== "live" && performance.now() - press.t0 < SHORT_PRESS_MS) {
    press.cancelled = true;
    press.ctl.abort();
    endListening(press);
    return noSpeech();
  }
  press.ctl.stop();
}

function endListening(press) {
  if (st.press === press) st.press = null;
  st.listening = false;
  stopBoil();
  renderControls();
}

function heard(press, result) {
  if (press.cancelled) return;
  endListening(press);
  if (result.live) return; // Tool results arrive through the Live socket.
  if (speech.MIC_ERRORS.has(result.error)) return micUnavailable();
  busy(() => handleText(result.text, "mic_browser"));
}

// A press under 0.5 s: nothing was said. In the middle of a question the question stays open.
function noSpeech() {
  if (st.mode === "idle") return showMisheard(prompts.no_speech);
  showReply(prompts.no_speech.roman, true);
  say(prompts.no_speech);
}

const micUnavailable = () => {
  renderMic(false);
  openManual("माइक नहीं चल रहा। यहाँ हाथ से भरें। · The mic is not working. Fill the record in here.");
};

function wireMic() {
  const mic = $("mic");
  const isHoldKey = (e) => e.key === " " || e.key === "Enter";
  mic.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    mic.setPointerCapture(e.pointerId);
    pressStart();
  });
  mic.addEventListener("pointerup", pressEnd);
  mic.addEventListener("pointercancel", pressEnd);
  mic.addEventListener("lostpointercapture", pressEnd);
  mic.addEventListener("keydown", (e) => {
    if (!isHoldKey(e)) return;
    e.preventDefault();
    if (!e.repeat) pressStart();
  });
  mic.addEventListener("keyup", (e) => {
    if (!isHoldKey(e)) return;
    e.preventDefault();
    pressEnd();
  });
  mic.addEventListener("blur", pressEnd);
  mic.addEventListener("contextmenu", (e) => e.preventDefault());
}

// ---------- start ----------
async function init() {
  buildBoxes();
  let config;
  try {
    config = await api("/api/config");
  } catch (err) {
    showError(err);
    return;
  }
  const params = new URLSearchParams(location.search);
  // ?station=<id> picks a station; no id, or an unknown one, gives the default (the Oven Line).
  station = config.stations.find((s) => s.id === params.get("station")) ?? config.station;
  witness = createWitness({ run: busy, onChange: () => renderControls(), announce: (text) => speech.speak(text, "hi-IN"),
    onUploaded: (data) => { if (engine === "live") live?.witness(data.witness_id); }, getContext: () => ({
    station_id: station.id, spoken_c: st.res?.fields?.temperature_c, engine,
    enabled: !st.busy && !st.listening && (engine === "live"
      ? ["idle", "readback", "asking", "confirm"].includes(st.mode)
      : ["readback", "asking", "confirm"].includes(st.mode)),
  }) });
  camera = createCamera({
    getContext: () => ({ enabled: engine === "live" && dialVideo }),
    sendFrame: (data) => live?.frame(data),
    upload: (file, options) => witness.upload(file, options),
  });
  languages = config.languages;
  let saved = null;
  try {
    saved = localStorage.getItem(LANG_KEY);
  } catch { /* storage refused: start in the first language */ }
  lang = languages.find((l) => l.code === saved) ?? languages[0];
  prompts = lang.prompts;
  $("station-name").textContent = station.name;
  $("operator").textContent = `Operator: ${station.operator}`;
  showExample();
  await document.fonts.ready;

  $("mic-disc").append(icon("mic"));
  buildEngine(config);
  buildLangs();
  buildStations(config.stations, params.has("tester"));
  // A station's own samples replace the oven ones; they carry no `lang`, so they show with Hindi only.
  buildSamples(station.samples ?? [...config.samples, ...languages.flatMap((l) => l.samples)]);
  sketchBox($("tester-card"));
  sketchBox($("typed-wrap"), { shadow: false });
  sketchBox($("send"), { shadow: false });
  sketchBox($("yes"), { fill: "yellow" });
  sketchBox($("no"));
  $("tester").open = true;
  if (params.has("embed")) document.body.classList.add("embed");
  const opener = new Map(), wired = new Set();
  for (const [buttonId, dialogId] of [["language-open", "language-dialog"], ["settings-open", "settings-dialog"], ["samples-open", "samples-dialog"], ["mic-sample", "samples-dialog"]]) {
    const button = $(buttonId), dialog = $(dialogId);
    button.addEventListener("click", () => { opener.set(dialog, button); if (dialogId === "samples-dialog") $("samples-why").hidden = true; dialog.showModal(); });
    if (!wired.has(dialog)) { // two buttons open the samples dialog: close it once, and return focus to the one that opened it
      wired.add(dialog);
      dialog.querySelector(".dialog-close").addEventListener("click", () => dialog.close());
      dialog.addEventListener("close", () => opener.get(dialog)?.focus());
    }
  }
  $("langs").addEventListener("click", (event) => {
    if (event.target.closest("button")) $("language-dialog").close();
  });
  if (params.has("tester")) $("samples-dialog").showModal();
  // The /demo fast path plays a sample for a judge with no mic: by ?sample=<n> on load or by message from the parent page.
  const playById = (id) => {
    const s = knownSamples.find((x) => x.id === id);
    if (!s) return;
    $("samples-dialog").close();
    runSample(s);
  };
  window.addEventListener("message", (event) => {
    if (event.origin === location.origin && event.data?.gawah === "play-sample") playById(String(event.data.id));
  });
  renderLang();
  renderMic();
  wireMic();
  ready = true;
  renderStatus();
  // Samples are built above, so a ?sample= link plays as soon as the page is ready, and a parent page (/demo) is told it can post.
  if (params.get("sample")) playById(/^\d+$/.test(params.get("sample")) ? `s${params.get("sample")}` : params.get("sample"));
  if (window.parent && window.parent !== window) window.parent.postMessage({ gawah: "operator-ready" }, location.origin);
  $("yes").addEventListener("click", () => busy(() => answerWith("yes")));
  $("no").addEventListener("click", () => busy(() => answerWith("no")));
  $("typed-form").addEventListener("submit", sendTyped);
  $("typed").closest?.(".typed-disclosure")?.addEventListener("toggle", (event) => { if (event.target.open) $("typed").focus(); });
  $("downtime").addEventListener("click", () => {
    if (engine === "live") {
      busy(() => live.text("Machine band"));
    } else {
      $("error").textContent = "Downtime requires Gemini Live. Select Gemini Live, then say the machine, reason and minutes.";
      $("error").hidden = false;
    }
  });
  try {
    offline = await createOffline({
      badge: $("unsent-badge"), netChip: $("net-chip"), dialog: $("unsent-dialog"), list: $("unsent-list"),
      retryAll: $("unsent-retry"), embedded: params.has("embed"),
    });
  } catch { /* no outbox: records go straight to the server as before */ }
  manual = createManual({ dialog: $("manual-dialog"), getStation: () => station, getSchema: () => productionRegister(station), onSubmit: saveManual });
  $("manual-open").addEventListener("click", () => openManual());
  $("manual-sample").addEventListener("click", () => { manual.close(); $("samples-dialog").showModal(); });
  window.addEventListener("pagehide", () => live?.close());
  new ResizeObserver(() => st.arrow?.handle.redraw()).observe($("values"));
  toIdle();
}

init();
