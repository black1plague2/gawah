/* Shared helpers for the account pages. Nothing is built from HTML strings: names and emails are shown with textContent. */
let token = null;

export async function me() {
  const r = await fetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" });
  const data = await r.json();
  token = data.csrf;
  return data;
}

export async function api(method, url, body) {
  if (method !== "GET" && !token) await me();
  const headers = {};
  if (method !== "GET") headers["X-CSRF-Token"] = token;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let r;
  try {
    r = await fetch(url, { method, headers, credentials: "same-origin", body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    return { ok: false, status: 0, data: { error: "network" } };
  }
  const data = await r.json().catch(() => ({}));
  if (data.csrf) token = data.csrf;
  return { ok: r.ok, status: r.status, data };
}

/* Sends a file as the request body (used for the factory logo). */
export async function upload(method, url, file) {
  if (!token) await me();
  let r;
  try {
    r = await fetch(url, { method, headers: { "X-CSRF-Token": token, "Content-Type": file.type }, credentials: "same-origin", body: file });
  } catch {
    return { ok: false, status: 0, data: { error: "network" } };
  }
  const data = await r.json().catch(() => ({}));
  return { ok: r.ok, status: r.status, data };
}

/* Hindi first, English second. Unknown codes fall back to the server's English message. */
const TEXT = {
  bad_login: ["ईमेल या पासवर्ड गलत है", "Email or password is wrong"],
  too_many_attempts: ["बहुत ज़्यादा कोशिशें। थोड़ी देर बाद फिर करें", "Too many tries. Wait a little"],
  email_taken: ["इस ईमेल का खाता पहले से है। साइन इन करें", "This email already has an account"],
  weak_password: ["पासवर्ड कम से कम 8 अक्षर का और आसान नहीं होना चाहिए", "Password must be at least 8 characters and not too simple"],
  weak_pin: ["PIN ठीक 4 अंकों का हो, 0000 या 1234 जैसा नहीं", "PIN must be 4 digits, not like 0000 or 1234"],
  invalid_email: ["सही ईमेल लिखें", "Enter a valid email"],
  invalid: ["सभी खाने भरें", "Fill in every field"],
  name_taken: ["इस नाम का कर्मचारी पहले से है। नाम के साथ पहला अक्षर जोड़ें", "A worker with this name exists"],
  bad_pin: ["नाम या PIN गलत है", "Name or PIN is wrong"],
  locked: ["PIN बहुत बार गलत हुआ। सुपरवाइज़र से अनलॉक कराएँ या कुछ देर रुकें", "Too many wrong PINs. Ask a supervisor to unlock"],
  auth_required: ["पहले साइन इन करें", "Sign in first"],
  forbidden: ["यह काम आपके खाते से नहीं हो सकता", "Your role cannot do this"],
  csrf: ["पेज दोबारा खोलकर फिर कोशिश करें", "Reload the page and try again"],
  signup_closed: ["नए कारखाने अभी जुड़ नहीं सकते", "Sign-up is closed"],
  logo_too_large: ["लोगो 200 KB से बड़ा नहीं होना चाहिए", "The logo must be at most 200 KB"],
  unsupported_logo: ["PNG, JPG या WebP लोगो चुनें", "Use a PNG, JPG or WebP logo"],
  empty_logo: ["लोगो की फ़ाइल चुनें", "Choose a logo image"],
  name_too_long: ["नाम 80 अक्षरों से छोटा रखें", "The name can be at most 80 characters"],
  busy: ["बहुत ज़्यादा बदलाव। एक मिनट रुककर फिर करें", "Too many changes; wait a minute and try again"],
  network: ["इंटरनेट नहीं है। फिर कोशिश करें", "No connection. Try again"],
};

/* [Hindi, English] for a code, or null: lets a page show one language. */
export function sayPair(code) {
  return TEXT[code] || null;
}

export function say(code, fallback) {
  const pair = TEXT[code];
  return pair ? `${pair[0]} · ${pair[1]}` : (fallback || code || "Error");
}

export function notice(box, kind, message) {
  box.textContent = message;
  box.dataset.kind = kind;
  box.hidden = !message;
}

/* One language at a time (GawahLang, when the page loads it). The last error is repainted when the switch is used. */
let lastFail = null;
let failWatched = false;

function paintFail() {
  if (!lastFail) return;
  const L = window.GawahLang;
  const text = L ? L.pick(lastFail.en, lastFail.hi) : `${lastFail.hi} · ${lastFail.en}`;
  notice(lastFail.box, "error", text);
}

export function fail(box, result) {
  const data = result.data || {};
  const pair = TEXT[data.error];
  let en = pair ? pair[1] : (data.message || data.error || "Error");
  let hi = pair ? pair[0] : en;
  if (typeof data.attempts_left === "number") {
    en += ` (${data.attempts_left} tries left)`;
    hi += ` (बचे प्रयास ${data.attempts_left})`;
  }
  lastFail = { box, en, hi };
  if (window.GawahLang && !failWatched) { failWatched = true; window.GawahLang.onChange(() => { if (lastFail && !lastFail.box.hidden) paintFail(); }); }
  paintFail();
}

export function clearFail() { lastFail = null; }

export function h(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v === true) node.setAttribute(k, "");
    else if (v !== false && v != null) node.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null) node.append(kid);
  return node;
}

export async function signOut() {
  await api("POST", "/api/auth/logout");
  location.href = "/signin";
}
