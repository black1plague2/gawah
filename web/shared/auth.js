/* Include on any page whose scripts call the API once GAWAH_AUTH_REQUIRED is on:
     <script src="/shared/auth.js"></script>   (a plain script, before the page's own modules)
   It does two things for same-origin fetch() calls and nothing else:
   1. adds X-CSRF-Token to POST/PUT/PATCH/DELETE (the token comes from /api/auth/me, fetched once);
   2. adds X-Gawah-Demo: 1 when the page is the /demo page or an embedded screen (?embed=1), so a signed-in owner
      looking at /demo never sees real data. */
(() => {
  const nativeFetch = window.fetch.bind(window);
  const demo = location.pathname.startsWith("/demo") || new URLSearchParams(location.search).get("embed") === "1";
  let token = null;

  async function csrf() {
    if (!token) {
      const r = await nativeFetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" });
      token = (await r.json()).csrf;
    }
    return token;
  }

  window.fetch = async (input, init = {}) => {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    if (url.origin !== location.origin) return nativeFetch(input, init);
    const method = (init.method || (typeof input !== "string" && input.method) || "GET").toUpperCase();
    const headers = new Headers(init.headers || (typeof input !== "string" ? input.headers : undefined));
    if (demo) headers.set("X-Gawah-Demo", "1");
    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
      headers.set("X-CSRF-Token", await csrf());
    }
    const res = await nativeFetch(input, { ...init, headers });
    if (res.status === 401 && !demo && !url.pathname.startsWith("/api/auth/")) {
      const target = location.pathname === "/operator" || location.pathname.startsWith("/operator/") ? "/worker" : "/signin";
      location.assign(target);
    }
    return res;
  };
})();
