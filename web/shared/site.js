// Decorates the marketing pages with the sketch kit once the fonts are in. Without JavaScript every page
// shows the same copy with the plain borders from base.css. Colours come from tokens.css through the kit.
import { sketchBox, sketchCircle, sketchSwash, sketchStrike, sketchTick, sketchArrow, drawOn, icon } from "/shared/instrument.js";

const all = (sel, root = document) => [...root.querySelectorAll(sel)];
await document.fonts.ready;

let seed = 40;
for (const el of all("[data-icon]")) el.prepend(icon(el.dataset.icon));
for (const el of all(".card, .btn, .value-box, .chip")) {
  sketchBox(el, { fill: el.matches(".yellow") ? "yellow" : "paper", shadow: !el.matches(".chip, .flat"), seed: seed++ });
}
for (const el of all(".disc")) sketchCircle(el);
for (const el of all(".swash")) sketchSwash(el, { seed: seed++ });
for (const el of all(".strike")) sketchStrike(el, { seed: seed++ });
for (const el of all(".tick")) sketchTick(el);

// Fat arrows between the two anchors inside each .gap. The kit sizes their layer to the whole document,
// so every layer is shrunk before any is redrawn; otherwise a layer drawn at a wider size keeps the page wide.
const arrows = all(".gap").map((gap) => ({ gap, arrow: sketchArrow(gap.children[0], gap.children[1], { seed: seed++ }) }));
const redraw = () => {
  for (const { arrow } of arrows) { arrow.svg.setAttribute("width", 0); arrow.svg.setAttribute("height", 0); }
  for (const { arrow } of arrows) arrow.redraw();
};
redraw();
// One frame later, so the kit's own redraws of resized boxes (also queued for the next frame) land first.
new ResizeObserver(() => requestAnimationFrame(redraw)).observe(document.body);

// Draw-on when a section first scrolls into view. The resting state is the finished drawing.
const play = (section) => {
  drawOn(section);
  for (const { gap, arrow } of arrows) if (section.contains(gap)) drawOn(arrow.svg);
};
const io = new IntersectionObserver((entries) => {
  for (const { isIntersecting, target } of entries) {
    if (!isIntersecting) continue;
    io.unobserve(target);
    play(target);
  }
}, { rootMargin: "0px 0px -15% 0px" });
// Two frames first, so the kit's own first resize redraw does not cut the animation short.
requestAnimationFrame(() => requestAnimationFrame(() => {
  for (const section of all("main section, main .page-head")) io.observe(section);
}));
