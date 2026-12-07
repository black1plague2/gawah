/* One language at a time. Shared by every owner page (Studio, Setup, QR, Owner, Team) and the worker app.
   A plain script, loaded in <head> (no inline script, CSP safe): it sets <html data-lang> before the page paints.
   Pages mark text as   <span data-en="Save" data-hi="सेव करें"></span>   (also data-ph-en / data-ph-hi for placeholders,
   data-aria-en / data-aria-hi for aria-labels) and add <span data-lang-toggle></span> where the switch should sit.
   Page scripts use GawahLang.pick(en, hi) for text they build, and GawahLang.onChange(fn) to re-render.
   The choice is remembered in localStorage under the same key the worker app uses. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (typeof window !== "undefined") {
    window.GawahLang = api.create({
      storage: (() => { try { return window.localStorage; } catch { return null; } })(),
      doc: document,
      defaultLang: document.documentElement.getAttribute("data-default-lang"),
    });
  }
})(this, function () {
  "use strict";
  const KEY = "gawah.worker.lang";
  const LANGS = ["hi", "en"];
  const DEVANAGARI = /[\u0900-\u097F]/;

  const valid = (v) => (LANGS.includes(v) ? v : null);

  /* "English text / हिन्दी पाठ" (the server and model messages) -> one side. */
  function splitBi(text, lang) {
    const s = String(text ?? "");
    let at = -1;
    for (let i = s.indexOf(" / "); i !== -1; i = s.indexOf(" / ", i + 1)) {
      const left = s.slice(0, i), right = s.slice(i + 3);
      if (DEVANAGARI.test(right) && !DEVANAGARI.test(left)) { at = i; break; }
    }
    if (at === -1) return s;
    return lang === "hi" ? s.slice(at + 3) : s.slice(0, at);
  }

  function create({ storage = null, doc = null, defaultLang = "en" } = {}) {
    let fallback = valid(defaultLang) || "en";
    let lang = fallback;
    const listeners = new Set();
    try { lang = valid(storage && storage.getItem(KEY)) || fallback; } catch { /* private mode: keep the default */ }

    const pick = (en, hi) => (lang === "hi" ? (hi || en) : en);

    function setText(node) {
      const en = node.getAttribute("data-en"), hi = node.getAttribute("data-hi");
      if (en == null && hi == null) return;
      node.textContent = pick(en ?? hi, hi ?? en);
      node.setAttribute("lang", lang === "hi" && hi ? "hi" : "en");
    }

    function apply(scope) {
      if (!doc) return;
      const rootEl = doc.documentElement;
      rootEl.setAttribute("data-lang", lang);
      rootEl.setAttribute("lang", lang);
      const where = scope || doc;
      where.querySelectorAll("[data-en],[data-hi]").forEach(setText);
      where.querySelectorAll("[data-ph-en]").forEach((n) => n.setAttribute("placeholder", pick(n.getAttribute("data-ph-en"), n.getAttribute("data-ph-hi"))));
      where.querySelectorAll("[data-aria-en]").forEach((n) => n.setAttribute("aria-label", pick(n.getAttribute("data-aria-en"), n.getAttribute("data-aria-hi"))));
      where.querySelectorAll("[data-lang-btn]").forEach((b) => b.setAttribute("aria-pressed", String(b.getAttribute("data-lang-btn") === lang)));
    }

    function set(next) {
      const v = valid(next);
      if (!v || v === lang) return lang;
      lang = v;
      try { if (storage) storage.setItem(KEY, lang); } catch { /* ignore */ }
      apply();
      listeners.forEach((fn) => { try { fn(lang); } catch { /* one page handler must not stop the rest */ } });
      return lang;
    }

    function buildToggles() {
      if (!doc) return;
      doc.querySelectorAll("[data-lang-toggle]").forEach((host) => {
        if (host.firstChild) return;
        host.classList.add("lang-switch");
        host.setAttribute("role", "group");
        host.setAttribute("aria-label", "Language / भाषा");
        for (const [code, label] of [["hi", "हिंदी"], ["en", "English"]]) {
          const b = doc.createElement("button");
          b.type = "button";
          b.className = "lang-btn";
          b.setAttribute("data-lang-btn", code);
          b.setAttribute("lang", code);
          b.textContent = label;
          b.addEventListener("click", () => set(code));
          host.append(b);
        }
      });
    }

    function ready() { buildToggles(); apply(); }
    if (doc) {
      doc.documentElement.setAttribute("data-lang", lang);
      if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", ready);
      else ready();
    }

    return {
      get: () => lang,
      set,
      pick,
      apply,
      onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); },
      splitBi: (text) => splitBi(text, lang),
      /* A <span> that follows the switch by itself, for text built in script. */
      text(en, hi, tag = "span") {
        const n = doc.createElement(tag);
        n.setAttribute("data-en", en);
        n.setAttribute("data-hi", hi);
        setText(n);
        return n;
      },
    };
  }

  return { create, splitBi, KEY, LANGS };
});
