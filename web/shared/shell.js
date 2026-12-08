/* Owner shell helper (plain script, CSP safe). Fills the factory name and the user chip in the sidebar and scrolls the
   active nav item into view on phones. Markup hooks: [data-shell-factory], .side-user (hidden until known),
   [data-shell-user-name], [data-shell-user-role], [data-shell-user-initials]. Nothing breaks if a hook is missing. */
(() => {
  const ROLES = { owner: ["Owner", "मालिक"], supervisor: ["Supervisor", "सुपरवाइज़र"], worker: ["Worker", "कर्मचारी"] };
  const doc = document;
  const L = () => window.GawahLang;
  const each = (sel, fn) => doc.querySelectorAll(sel).forEach(fn);
  let me = null;

  function paint() {
    if (!me) return;
    const name = me.user && me.user.name;
    const factory = me.factory && me.factory.name;
    if (factory) each("[data-shell-factory]", (n) => { n.textContent = factory; });
    const box = doc.querySelector(".side-user");
    if (!box || !name) return;
    const role = ROLES[me.role] || ROLES[me.user.role];
    const initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
    each("[data-shell-user-name]", (n) => { n.textContent = name; });
    each("[data-shell-user-initials]", (n) => { n.textContent = initials; });
    each("[data-shell-user-role]", (n) => { n.textContent = role ? (L() ? L().pick(role[0], role[1]) : role[0]) : ""; });
    box.hidden = false;
  }

  function reveal() {
    const cur = doc.querySelector(".side-links [aria-current='page']");
    if (cur && cur.scrollIntoView && window.matchMedia("(max-width: 900px)").matches) cur.scrollIntoView({ inline: "center", block: "nearest" });
  }

  fetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" })
    .then((r) => (r.ok ? r.json() : null)).then((j) => { me = j; paint(); }).catch(() => {});
  if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", reveal); else reveal();
  if (L()) L().onChange(paint);
})();
