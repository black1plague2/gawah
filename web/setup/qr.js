import { stickerNames } from "/setup/qr-names.js";

const L = window.GawahLang;
const p = (en, hi) => L.pick(en, hi);
let stationsCache = null;
let brand = { name: "", logo_url: null }; // the factory name (Hindi and English) and logo printed on every sticker
let noticeRaw = "";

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
  svg.setAttribute("aria-label", p(`QR code for ${text}`, `${text} का QR कोड`));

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
  const names = stickerNames(station);
  const box = el("div", { class: "qr-box" }, makeQrSvg(url));
  const owner = brand.name || brand.logo_url
    ? el("span", { class: "qr-factory" },
        brand.logo_url ? el("img", { class: "qr-logo", src: brand.logo_url, alt: "" }) : null,
        brand.name ? el("span", { class: "qr-factory-name" }, brand.name) : null)
    : null;
  const meta = el(
    "div",
    { class: "qr-meta" },
    owner,
    el("span", { class: "qr-brand" }, "गवाह · Gawah"),
    names.hi ? el("span", { class: "qr-hi", lang: "hi" }, names.hi) : null,
    el("span", { class: "qr-en" }, names.en),
    el("span", { class: "qr-url" }, url)
  );
  return el("article", { class: "qr-sticker" }, box, meta);
}

const ERRORS = {
  no_stations: ["No stations found. Add a station in Setup first.", "कोई स्टेशन नहीं मिला। पहले सेटअप में स्टेशन जोड़ें।"],
  owner_only: ["Owner sign-in is needed for QR sheets.", "QR शीट के लिए मालिक का साइन-इन चाहिए।"],
};
function showError(key) {
  noticeRaw = key;
  msgEl.dataset.kind = "error";
  msgEl.textContent = p(...ERRORS[key]);
  msgEl.hidden = false;
}

function renderSheets(stations) {
  stationsCache = stations;
  sheetsEl.replaceChildren();
  if (!stations.length) {
    showError("no_stations");
    printBtn.disabled = true;
    return;
  }
  noticeRaw = "";
  msgEl.hidden = true;
  printBtn.disabled = false;

  const pageCount = Math.ceil(stations.length / STICKERS_PER_PAGE);
  countEl.textContent = p(`${stations.length} station(s) · ${pageCount} A4 sheet(s), 8 stickers per page`, `${stations.length} स्टेशन · ${pageCount} A4 शीट, हर पेज पर 8 स्टीकर`);

  for (let i = 0; i < stations.length; i += STICKERS_PER_PAGE) {
    const chunk = stations.slice(i, i + STICKERS_PER_PAGE);
    const page = el("section", { class: "qr-page", "aria-label": p(`QR sheet page ${i / STICKERS_PER_PAGE + 1}`, `QR शीट पेज ${i / STICKERS_PER_PAGE + 1}`) });
    for (const st of chunk) page.append(buildSticker(st));
    sheetsEl.append(page);
  }
}

L.onChange(() => {
  if (stationsCache) renderSheets(stationsCache);
  else if (noticeRaw) showError(noticeRaw);
});

printBtn.addEventListener("click", () => window.print());

async function init() {
  const meRes = await fetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" });
  const status = await meRes.json();
  if (status.auth_required && !status.authenticated) {
    location.assign("/signin");
    return;
  }
  if (status.role !== "owner" && status.role !== "demo") {
    showError("owner_only");
    printBtn.disabled = true;
    return;
  }
  whoEl.textContent = [status.factory?.name, status.user?.name].filter(Boolean).join(" · ");

  const brandRes = await fetch("/api/branding", { credentials: "same-origin" }).catch(() => null);
  const branding = brandRes && brandRes.ok ? await brandRes.json() : {};
  const english = status.factory?.name || "";
  brand = {
    name: branding.name_hi && branding.name_hi !== english ? [branding.name_hi, english].filter(Boolean).join(" · ") : english,
    logo_url: branding.logo_url || null,
  };

  const stRes = await fetch("/api/stations", { credentials: "same-origin" });
  const data = stRes.ok ? await stRes.json() : { stations: [] };
  renderSheets(data.stations || []);
}

init();
