const sheetsEl = document.getElementById("qr-sheets");
const msgEl = document.getElementById("qr-msg");
const whoEl = document.getElementById("who");
const countEl = document.getElementById("qr-count");
const printBtn = document.getElementById("print-btn");

const STICKERS_PER_PAGE = 8;
const SVG_NS = "http://www.w3.org/2000/svg";

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (v != null) node.setAttribute(k, v);
  }
  for (const c of children.flat()) if (c != null) node.append(c);
  return node;
}

function makeQrSvg(text) {
  const qr = window.qrcode(0, "M");
  qr.addData(text);
  qr.make();
  const count = qr.getModuleCount();
  const margin = 2;
  const size = count + margin * 2;
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${size} ${size}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `QR code for ${text}`);

  const bg = document.createElementNS(SVG_NS, "rect");
  bg.setAttribute("width", String(size));
  bg.setAttribute("height", String(size));
  bg.setAttribute("fill", "#FFFFFF");
  svg.append(bg);

  let d = "";
  for (let r = 0; r < count; r++) {
    for (let c = 0; c < count; c++) {
      if (qr.isDark(r, c)) {
        d += `M${c + margin},${r + margin}h1v1h-1z`;
      }
    }
  }
  const path = document.createElementNS(SVG_NS, "path");
  path.setAttribute("d", d);
  path.setAttribute("fill", "#14171A");
  svg.append(path);
  return svg;
}

function buildSticker(station) {
  const url = `${location.origin}/s/${encodeURIComponent(station.id)}`;
  const box = el("div", { class: "qr-box" }, makeQrSvg(url));
  const meta = el(
    "div",
    { class: "qr-meta" },
    el("span", { class: "qr-brand" }, "गवाह · Gawah"),
    el("span", { class: "qr-hi", lang: "hi" }, station.name_hi || station.name),
    el("span", { class: "qr-en" }, station.name),
    el("span", { class: "qr-url" }, url)
  );
  return el("article", { class: "qr-sticker" }, box, meta);
}

function renderSheets(stations) {
  sheetsEl.replaceChildren();
  if (!stations.length) {
    msgEl.dataset.kind = "error";
    msgEl.textContent = "No stations found. Add stations in Setup first. / अभी कोई स्टेशन नहीं है, पहले सेटअप में जोड़ें।";
    msgEl.hidden = false;
    printBtn.disabled = true;
    return;
  }
  msgEl.hidden = true;
  printBtn.disabled = false;

  const pageCount = Math.ceil(stations.length / STICKERS_PER_PAGE);
  countEl.textContent = `${stations.length} station(s) · ${pageCount} A4 sheet(s), 8 stickers per page`;

  for (let i = 0; i < stations.length; i += STICKERS_PER_PAGE) {
    const chunk = stations.slice(i, i + STICKERS_PER_PAGE);
    const page = el("section", { class: "qr-page", "aria-label": `QR sheet page ${i / STICKERS_PER_PAGE + 1}` });
    for (const st of chunk) page.append(buildSticker(st));
    sheetsEl.append(page);
  }
}

printBtn.addEventListener("click", () => window.print());

async function init() {
  const meRes = await fetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" });
  const status = await meRes.json();
  if (status.auth_required && !status.authenticated) {
    location.assign("/signin");
    return;
  }
  if (status.role !== "owner" && status.role !== "demo") {
    msgEl.dataset.kind = "error";
    msgEl.textContent = "Owner sign-in required for QR sheets. / QR शीट केवल मालिक के लिए है।";
    msgEl.hidden = false;
    printBtn.disabled = true;
    return;
  }
  whoEl.textContent = [status.factory?.name, status.user?.name].filter(Boolean).join(" · ");

  const stRes = await fetch("/api/stations", { credentials: "same-origin" });
  const data = stRes.ok ? await stRes.json() : { stations: [] };
  renderSheets(data.stations || []);
}

init();
