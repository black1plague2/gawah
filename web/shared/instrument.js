const NS = "http://www.w3.org/2000/svg";
export const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const handle = () => ({remove() {}, redraw() {}});
export const sketchBox = handle, sketchCircle = handle, sketchLoop = handle, sketchSwash = handle;
export function sketchStrike(el) { el.classList.add("struck"); return {remove() { el.classList.remove("struck"); }}; }
export function sketchTick(el) { el.textContent = "✓"; return handle(); }
export function sketchArrow() { return {...handle(), svg: document.createElementNS(NS, "svg")}; }
export const drawOn = () => Promise.resolve();
const paths = {
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  batch: '<path d="M9 4 7 20M17 4l-2 16M4 9h16M3 15h16"/>',
  machine: '<rect x="3" y="9" width="18" height="10"/><path d="M7 9V5h5v4M16 13h2"/>',
  temperature: '<path d="M10 14V5a2 2 0 0 1 4 0v9a4 4 0 1 1-4 0z"/>',
  rejects: '<circle cx="12" cy="12" r="8"/><path d="m9 9 6 6m0-6-6 6"/>',
  tick: '<path d="m5 12 5 5 9-10"/>', cross: '<path d="m5 5 14 14M19 5 5 19"/>'
};
export function icon(name) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true"); svg.innerHTML = paths[name] || "";
  return svg;
}
