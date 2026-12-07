// Bad-internet support for the operator screen: the outbox, the "Not sent yet" badge and list,
// the offline chip, and the service worker that lets the page open with no signal.
// station.js only calls submit() when a record is ready; everything else lives here.
import { createOutbox, openStore, fetchSender, watchConnection, webLock } from "/station/outbox.js";

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

export async function createOffline({ badge, netChip, dialog, list, retryAll, embedded = false }) {
  const store = await openStore();
  const outbox = createOutbox({
    store, send: fetchSender(), lock: webLock(),
    isOnline: () => navigator.onLine !== false,
    onChange: render,
  });
  watchConnection(outbox);

  function renderNet() {
    const offline = navigator.onLine === false;
    netChip.hidden = !offline;
  }
  window.addEventListener("online", renderNet);
  window.addEventListener("offline", renderNet);
  renderNet();

  function render(entries) {
    const n = entries.length;
    badge.hidden = n === 0;
    badge.replaceChildren(el("span", "badge-hi", "अभी भेजा नहीं गया"), el("span", "badge-en", ` Not sent yet (${n})`));
    badge.lang = "en";
    if (!n && dialog.open) dialog.close();
    list.replaceChildren(...entries.map((e) => {
      const li = el("li", "unsent-item");
      const text = el("span", "unsent-text", e.meta?.summary ?? "Record");
      const state = el("span", "unsent-state note", e.state === "failed"
        ? `Refused by the server: ${e.lastError ?? ""}`
        : e.attempts ? "Will try again by itself" : "Waiting to send");
      state.dataset.state = e.state;
      const again = el("button", "btn", "Try again");
      again.type = "button";
      again.addEventListener("click", () => outbox.retryNow(e.key));
      const drop = el("button", "btn", "Delete");
      drop.type = "button";
      drop.addEventListener("click", () => { if (confirm("Delete this record from the phone? It was never sent.")) outbox.discard(e.key); });
      li.append(text, state, again, drop);
      return li;
    }));
  }

  badge.addEventListener("click", () => dialog.showModal());
  dialog.querySelector(".dialog-close").addEventListener("click", () => dialog.close());
  retryAll.addEventListener("click", () => outbox.flush({ force: true }));

  render(await outbox.list());
  outbox.flush(); // anything left from before the last reload

  // The service worker caches the page and its scripts so /operator opens with no signal. It is left
  // out of the /demo iframe so the judging demo behaves exactly as before.
  if (!embedded && "serviceWorker" in navigator && globalThis.isSecureContext) {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
  }

  return {
    outbox,
    durable: store.durable,
    // Save on the phone first, then send. sent=false means "kept on this phone, will go when the signal is back".
    async submit(payload, { endpoint, summary }) {
      const done = await outbox.submit(payload, { endpoint, meta: { summary } });
      if (!done.sent) {
        // The server read it and said no (for example a value out of range): tell the worker now, as
        // before, instead of parking a record that can never be accepted.
        const entry = (await outbox.list()).find((e) => e.key === done.entry.key);
        if (entry?.state === "failed") {
          await outbox.discard(entry.key);
          throw Object.assign(new Error(entry.lastError ?? "Refused"), { status: entry.lastStatus });
        }
      }
      return done;
    },
  };
}
