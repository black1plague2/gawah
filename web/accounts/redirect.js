/* Where a worker goes after the PIN. Plain functions, no browser, so `node --test` can check them. */
const STATION_ID = /^[a-z0-9][a-z0-9_-]{0,63}$/;

/* Only a path on this site: starts with one "/", never "//" or "/\", no scheme, no control characters. */
export function safeNext(raw) {
  if (typeof raw !== "string" || raw.length === 0 || raw.length > 300) return null;
  if (raw[0] !== "/" || raw[1] === "/" || raw[1] === "\\") return null;
  if (/[\u0000-\u001f\u007f\\]/.test(raw)) return null;
  return raw;
}

/* next wins. Otherwise: the demo factory keeps /operator; a pilot factory goes to the phone's last station, then to
   the worker app (which has the scan button). */
export function afterWorkerLogin({ next, demo, lastStation }) {
  const wanted = safeNext(next);
  if (wanted) return wanted;
  if (demo) return "/operator";
  if (typeof lastStation === "string" && STATION_ID.test(lastStation)) return `/s/${lastStation}`;
  return "/worker-ui/";
}

/* Where an owner or supervisor goes after signing in. A new owner (no stations yet) is sent to the setup wizard;
   everyone else lands on the team page as before. stationCount is null when it could not be read. */
export function afterOwnerLogin({ role, stationCount }) {
  if (role === "owner" && stationCount === 0) return "/setup";
  return "/team";
}
