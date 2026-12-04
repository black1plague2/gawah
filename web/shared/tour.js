// Guided tour over the real operator screen and the real dashboard. Loaded only when the address
// carries ?tour (see the one-line loader in operator.html and dashboard.html). There is no backdrop:
// the visitor makes the real clicks and the sheet only points. station.js and dashboard.js are not
// changed; the tour reads body[data-state] on the operator screen and the rows in #log-body.
import { sketchBox } from "/shared/instrument.js";

const css = Object.assign(document.createElement("link"), { rel: "stylesheet", href: "/shared/tour.css" });
document.head.append(css);
await new Promise((done) => { css.onload = css.onerror = done; });

const $ = (sel) => document.querySelector(sel);
const shown = (el) => (el && !el.hidden && el.getClientRects().length ? el : null);
const WAIT_MS = 30000;
const GAP = 16; // room between the sheet and the control it points at

// until: the screen state that moves the tour on (no Next button).
// backOnIdle: the row was dropped ("Nahi"), so the tour goes back to "Play the sample".
const STEPS = [
  { target: () => $("#mic"), title: "The operator's phone",
    text: 'On the floor, the operator holds this button and says the batch record in one sentence. In this tour a sample clip speaks for you. One row, marked "Sample", will be saved to the shared demo log.' },
  { target: () => [...document.querySelectorAll("#samples .sample")].find(shown), until: "readback", title: "Play the sample",
    text: 'Click "Normal batch". The clip says: "Batch chaudah, oven do, ek sau assi degree, teen reject."' },
  { target: () => $("#values"), backOnIdle: true, title: "One sentence, four fields",
    text: 'Batch 14, Oven 2, 180 °C, 3 rejects. The app reads them back and asks "Sahi hai?" ("Is that right?"). Nothing is saved yet.' },
  { target: () => $("#yes"), until: "saved", backOnIdle: true, title: "Say yes",
    text: 'Click "Haan" (yes). On the floor the operator says it aloud. "Nahi" would throw the row away.' },
  // The saved line goes away after a few seconds; the dashboard link under it stays.
  { target: () => shown($("#saved")) ?? $("#dash-link"), go: ["See the owner's dashboard", "/dashboard?tour=1"], title: "Saved",
    text: '"Save ho gaya" means "Saved". Now see what the owner sees.' },
  { target: () => $("#log-body .log-row"), title: "The owner's log, in English",
    text: 'The newest row is at the top. Yours is batch 14. Tap it to see the words that were heard and its source, "Sample".' },
  { target: () => $("#shift"), next: "Finish", title: "The shift at a glance",
    text: "Batches logged, out-of-limit values, rejects per oven, and how many spoken logs were heard right first time. A fresh demo starts with batch 11 at 196 °C, flagged: the limit is 170 to 190 °C." },
];
const END = [["Speak a batch yourself", "/operator"], ["See both screens", "/demo"], ["Back to the website", "/"]];

const sheet = document.createElement("aside");
sheet.className = "tour card";
sheet.setAttribute("role", "region");
sheet.setAttribute("aria-label", "Guided tour");
sheet.innerHTML = `<div class="tour-text" id="tour-text" aria-live="polite">
  <p class="note tour-count"></p><h2 class="title tour-title"></h2><p class="tour-body"></p>
  <p class="note tour-wait" hidden>Still waiting. Click the highlighted button, or end the tour and try the screen yourself.</p>
</div><div class="tour-buttons"></div>`;
const [count, title, body, wait, buttons] = [".tour-count", ".tour-title", ".tour-body", ".tour-wait", ".tour-buttons"].map((s) => sheet.querySelector(s));
document.body.append(sheet);
sketchBox(sheet);

let cur = 0;
let marked = null;
let lastState = document.body.dataset.state;
let timer;
let settleUntil = 0; // the screen may still be filling in above the control just after it is shown
const SETTLE_MS = 2000;

// The body padding lets the page scroll clear of the fixed sheet; the scroll padding keeps a control that gets
// keyboard focus above the sheet instead of under it (WCAG 2.4.11).
const pad = () => {
  const px = `${sheet.offsetHeight + 2 * GAP}px`;
  document.body.style.paddingBottom = px;
  document.documentElement.style.scrollPaddingBottom = px;
};
const ro = new ResizeObserver(pad);
ro.observe(sheet);

// A link when action is an address, else a button. The primary one gets the yellow fill.
function control(label, primary, action) {
  const c = document.createElement(typeof action === "string" ? "a" : "button");
  c.className = "btn";
  c.textContent = label;
  if (primary) c.dataset.primary = "";
  if (typeof action === "string") c.href = action;
  else { c.type = "button"; c.addEventListener("click", action); }
  return c;
}

function setButtons(list) {
  buttons.replaceChildren(...list, control("End tour", false, stop));
  for (const c of buttons.children) sketchBox(c, { fill: "primary" in c.dataset ? "yellow" : "paper", shadow: false });
}

function covered(el) {
  const r = el.getBoundingClientRect();
  const s = sheet.getBoundingClientRect();
  return r.bottom > s.top - GAP && r.right > s.left && r.left < s.right;
}

// The control goes to the middle of the screen, then clear of the sheet if the two overlap.
function reveal(el) {
  el.scrollIntoView({ block: "center" });
  if (!covered(el)) return;
  const r = el.getBoundingClientRect();
  scrollBy(0, Math.min(r.bottom - sheet.getBoundingClientRect().top + GAP, r.top - GAP)); // a tall one keeps its top in view
}

function show(i) {
  cur = i;
  clearTimeout(timer);
  const step = STEPS[i];
  count.hidden = false;
  count.textContent = `Step ${i + 1} of ${STEPS.length}`;
  title.textContent = step.title;
  body.textContent = step.text;
  wait.hidden = true;
  const list = [];
  if (step.go) list.push(control(step.go[0], true, step.go[1]));
  else if (!step.until) list.push(control(step.next ?? "Next", true, () => (i + 1 < STEPS.length ? show(i + 1) : finish())));
  setButtons(list);
  pad();
  marked?.classList.remove("tour-target");
  marked = null;
  sync(true);
  timer = setTimeout(() => { if (step.until || !marked) wait.hidden = false; }, WAIT_MS);
  if (!step.until) list[0].focus({ preventScroll: true }); // a step that needs a click in the app focuses that control in sync()
}

function finish() {
  cur = STEPS.length;
  clearTimeout(timer);
  marked?.classList.remove("tour-target");
  marked = null;
  count.hidden = true;
  title.textContent = "That is the whole loop.";
  body.textContent = "Spoken once, read back, confirmed, on the dashboard.";
  wait.hidden = true;
  const links = END.map(([label, href], k) => control(label, k === 0, href));
  setButtons(links);
  pad();
  links[0].focus({ preventScroll: true });
}

function stop() {
  clearTimeout(timer);
  mo.disconnect();
  ro.disconnect();
  document.removeEventListener("keydown", onKey);
  marked?.classList.remove("tour-target");
  const hadFocus = sheet.contains(document.activeElement);
  sheet.remove();
  document.body.style.paddingBottom = "";
  document.documentElement.style.scrollPaddingBottom = "";
  if (hadFocus) { // the focused tour button is gone: keep keyboard focus in the page, not on the body
    const main = $("main");
    main.tabIndex = -1;
    main.focus({ preventScroll: true });
  }
  const url = new URL(location.href);
  url.searchParams.delete("tour");
  history.replaceState(history.state, "", url);
}

// Operator screen only: the sample panel open and the Hindi samples showing (the device may remember Marathi).
function setUp() {
  $("#tester").open = true;
  const hindi = $("#langs button");
  if (hindi && hindi.getAttribute("aria-pressed") !== "true") hindi.click();
}

function sync(force = false) {
  const state = document.body.dataset.state;
  if (state !== lastState) {
    const was = lastState;
    lastState = state;
    if (was === "loading") setUp();
    const j = STEPS.findIndex((s, k) => k >= cur && s.until === state);
    if (j >= 0) return show(j + 1);
    if (state === "idle" && STEPS[cur]?.backOnIdle) return show(1);
  }
  const el = STEPS[cur]?.target() ?? null;
  if (el === marked && !force) {
    if (el && Date.now() < settleUntil && covered(el)) reveal(el); // content above it grew and pushed it down
    return;
  }
  const appeared = !marked;
  marked?.classList.remove("tour-target");
  marked = el;
  if (el) {
    el.classList.add("tour-target");
    if (force || appeared) {
      settleUntil = Date.now() + SETTLE_MS;
      reveal(el);
      if (STEPS[cur].until) el.focus({ preventScroll: true });
    }
  }
}

const mo = new MutationObserver(() => sync());
mo.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["data-state", "hidden"] });

function onKey(e) {
  if (e.key === "Escape") stop();
}
document.addEventListener("keydown", onKey);

const onOperator = Boolean($("#mic"));
if (onOperator && lastState && lastState !== "loading") setUp();
show(onOperator ? 0 : 5); // steps 6 and 7 are on the dashboard
// The live region is filled in the task that creates it, so a screen reader may skip the first step. The focused
// Next button carries the step as its description; later steps are read out by the live region.
buttons.firstElementChild.setAttribute("aria-describedby", "tour-text");
