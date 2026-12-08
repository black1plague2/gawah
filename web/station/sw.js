// Service worker for the operator page. It is served at /sw.js so it can cover the whole site, but it
// only touches the operator page, its scripts, styles, fonts and /api/config. Everything else, above
// all every POST, goes straight to the network: saving records is the outbox's job, not ours.
const CACHE = "gawah-operator-v6";
const SHELL = [
  "/operator",
  "/shared/auth.js", "/shared/tokens.css", "/shared/base.css", "/shared/components.css", "/shared/favicon.svg", "/shared/instrument.js",
  "/station/station.css", "/station/station.js", "/station/outbox.js", "/station/offline.js", "/station/manual.js",
  "/station/register-schema.js", "/station/speech.js", "/station/live.js", "/station/witness.js", "/station/camera.js",
  "/station/pcm-worklet.js",
  "/shared/fonts/plus-jakarta-sans-latin.woff2", "/shared/fonts/plus-jakarta-sans-latin-ext.woff2",
  "/shared/fonts/mukta-400.woff2", "/shared/fonts/mukta-500.woff2", "/shared/fonts/mukta-700.woff2", "/shared/fonts/mukta-800.woff2",
  "/shared/fonts/kalam-devanagari-400-normal.woff2", "/shared/fonts/kalam-latin-400-normal.woff2",
  "/shared/fonts/kalam-devanagari-700-normal.woff2", "/shared/fonts/kalam-latin-700-normal.woff2",
  "/shared/fonts/patrick-hand-latin-400-normal.woff2",
  "/worker-ui/index.html", "/worker-ui/worker.js", "/worker-ui/state.js", "/worker-ui/worker.css", "/vendor/jsqr.js",
  "/api/config",
];
const NETWORK_WAIT_MS = 4000; // on a weak signal, show the saved copy rather than wait forever

self.addEventListener("install", (event) => {
  // One missing file must not stop the worker from installing.
  event.waitUntil(caches.open(CACHE).then((cache) => Promise.all(SHELL.map((url) => cache.add(url).catch(() => {})))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

const isShellPath = (path) => path === "/operator" || path.startsWith("/shared/") || path.startsWith("/station/")
  || path.startsWith("/worker-ui/") || path === "/vendor/jsqr.js";

// A machine sticker opens /s/<id>. Every station shares one page, so one saved copy serves them all offline. The
// copy is kept only from a real answer: a sign-in redirect or a "not found" page is never saved as the worker page.
const WORKER_PAGE = "/s/";
async function workerPage(request) {
  const cache = await caches.open(CACHE);
  try {
    const fresh = await Promise.race([
      fetch(request),
      new Promise((_, reject) => setTimeout(() => reject(new Error("slow")), NETWORK_WAIT_MS)),
    ]);
    if (fresh.ok && !fresh.redirected) cache.put(WORKER_PAGE, fresh.clone());
    return fresh;
  } catch (err) {
    const saved = await cache.match(WORKER_PAGE);
    if (saved) return saved;
    throw err;
  }
}

async function networkFirst(request, key) {
  const cache = await caches.open(CACHE);
  try {
    const fresh = await Promise.race([
      fetch(request),
      new Promise((_, reject) => setTimeout(() => reject(new Error("slow")), NETWORK_WAIT_MS)),
    ]);
    if (fresh.ok) cache.put(key, fresh.clone());
    return fresh;
  } catch (err) {
    const saved = await cache.match(key, { ignoreSearch: false });
    if (saved) return saved;
    throw err;
  }
}

// Fonts never change under the same name: show the saved copy now, refresh it for next time.
async function staleWhileRevalidate(request) {
  const cache = await caches.open(CACHE);
  const saved = await cache.match(request);
  const refresh = fetch(request).then((fresh) => { if (fresh.ok) cache.put(request, fresh.clone()); return fresh; });
  if (saved) { refresh.catch(() => {}); return saved; }
  return refresh;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.origin) return;
  if (request.mode === "navigate" && url.pathname === "/operator") {
    // The page itself, with any ?station=... query: fall back to the saved copy of /operator.
    event.respondWith(networkFirst(request, "/operator").catch(() => caches.match("/operator")));
  } else if (request.mode === "navigate" && /^\/s\/[^/]+\/?$/.test(url.pathname)) {
    event.respondWith(workerPage(request));
  } else if (url.pathname === "/api/config") {
    event.respondWith(networkFirst(request, "/api/config"));
  } else if (url.pathname.startsWith("/shared/fonts/")) {
    event.respondWith(staleWhileRevalidate(request));
  } else if (isShellPath(url.pathname)) {
    // Scripts and styles: the fresh copy when the network answers, so a new version is never hidden
    // behind an old saved one; the saved copy when it does not.
    event.respondWith(networkFirst(request, request.url));
  }
});
