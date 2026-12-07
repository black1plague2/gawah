// The worker screen's brain, with no browser in it so `node --test` can run it.
// worker.js feeds it facts (online? how many records are waiting? what did the server say?) and paints the answer.

export const STATION_ID = /^[a-z0-9][a-z0-9_-]{0,63}$/;

// Hindi first, English second. One table, so the two languages cannot drift apart.
export const TEXT = {
  record_voice: ["बोलकर रिकॉर्ड करें", "Record using your voice"],
  hold_to_speak: ["दबाए रखें और बोलें", "Hold and speak"],
  listening: ["सुन रहे हैं… बोलिए", "Listening… speak now"],
  thinking: ["समझ रहे हैं…", "Working it out…"],
  hold_longer: ["बटन दबाए रखकर बोलें", "Keep the button pressed while you speak"],
  voice_off: ["आवाज़ अभी उपलब्ध नहीं। हाथ से भरें।", "Voice is not available. Use manual entry."],
  voice_unsupported: ["इस फ़ोन पर माइक नहीं चल सकता। हाथ से भरें।", "The microphone cannot be used here. Use manual entry."],
  take_photo: ["फोटो लें", "Take photo"],
  photo_na: ["इस रजिस्टर में फोटो जाँच नहीं है", "This register has no photo check"],
  manual_entry: ["हाथ से भरें", "Manual entry"],
  scan_machine: ["मशीन स्कैन करें", "Scan machine"],
  scan_hint: ["मशीन पर लगे QR कोड को कैमरे के सामने रखें", "Point the camera at the QR sticker on the machine"],
  scan_not_ours: ["यह मशीन का QR नहीं है", "That is not a machine QR code"],
  scan_no_camera: ["कैमरा नहीं खुला। फ़ोन के कैमरे से QR स्कैन करें।", "The camera did not open. Scan the QR with the phone camera."],
  cancel: ["रद्द करें", "Cancel"],
  language: ["English", "हिन्दी"],
  saved: ["सेव हो गया ✓", "Saved ✓"],
  saved_review: ["सेव हो गया ✓ सुपरवाइज़र देखेगा", "Saved ✓ A supervisor will check it"],
  queued: ["अभी नहीं भेजा, नेट आने पर भेज देंगे", "Not sent yet, will send when online"],
  refused: ["सेव नहीं हुआ", "Not saved"],
  yes: ["हाँ", "Yes"],
  no: ["नहीं", "No"],
  confirm_q: ["क्या यह सही है?", "Is this right?"],
  heard: ["आपने कहा", "You said"],
  online: ["ऑनलाइन", "Online"],
  offline: ["ऑफ़लाइन", "Offline"],
  waiting: ["भेजना बाकी", "waiting to send"],
  unsent_title: ["अभी भेजा नहीं गया", "Not sent yet"],
  unsent_note: ["ये रिकॉर्ड फ़ोन में सुरक्षित हैं। नेट आने पर अपने आप चले जाएँगे।", "These records are safe on this phone. They go by themselves when the signal is back."],
  send_now: ["अभी भेजें", "Send now"],
  close: ["बंद करें", "Close"],
  no_data: ["अभी कोई जानकारी नहीं", "no data yet"],
  loading: ["खुल रहा है…", "Loading…"],
  not_found: ["यह मशीन नहीं मिली", "Machine not found"],
  load_failed: ["मशीन की जानकारी नहीं आई। नेट जाँचें।", "Could not load the machine. Check the signal."],
  pick_register: ["कौन-सा रजिस्टर?", "Which register?"],
  photo_taken: ["फोटो मिल गया ✓", "Photo received ✓"],
  photo_expired: ["यह फोटो पुरानी हो गई। नई फोटो लें।", "This photo has expired. Take a new one."],
  live_stopped: ["आवाज़ बंद हो गई। हाथ से भरें।", "Voice stopped. Fill the record in by hand."],
};

export const pair = (key) => TEXT[key] ?? [key, key];

export function primaryLanguage(stored) {
  return stored === "en" ? "en" : "hi";
}

export function otherLanguage(language) {
  return language === "en" ? "hi" : "en";
}

// ---- the connection dot ----
// green: online and nothing waiting; amber: online with records still on the phone, or Wi-Fi but our server cannot
// be reached; red: no connection. `queued` counts records saved on the phone that the server has not accepted yet.
// `reachable` is false when the last send or check to our server failed (the phone's own "online" flag only knows
// about Wi-Fi, not about our server).
export function connectionState({ online, queued = 0, reachable = true } = {}) {
  const waiting = Math.max(0, Number.isFinite(queued) ? Math.floor(queued) : 0);
  if (online === false) return { kind: "offline", dot: "red", queued: waiting, label: pair("offline") };
  if (reachable === false) return { kind: "unreachable", dot: "amber", queued: waiting, label: pair("offline") };
  if (waiting > 0) return { kind: "queued", dot: "amber", queued: waiting, label: pair("online") };
  return { kind: "online", dot: "green", queued: 0, label: pair("online") };
}

// ---- can we reach our server? ----
// `ping()` resolves true when the server answered (any answer, even an error page), false or throws when it did not.
// `report(ok)` is for the real traffic: a send that failed, or one that got through. The timer is injectable for tests.
export const PING_EVERY_MS = 20_000;

export function createReachability({ ping, onChange = () => {}, intervalMs = PING_EVERY_MS, timers = globalThis } = {}) {
  let reachable = true; // until something fails, assume the best
  let handle = null;
  const report = (ok) => {
    const next = ok !== false;
    if (next !== reachable) { reachable = next; onChange(reachable); }
  };
  const check = async () => {
    let ok = false;
    try { ok = (await ping()) === true; } catch { ok = false; }
    report(ok);
    return ok;
  };
  return {
    get reachable() { return reachable; },
    report, check,
    start() { if (handle === null) { handle = timers.setInterval(check, intervalMs); check(); } },
    stop() { if (handle !== null) { timers.clearInterval(handle); handle = null; } },
  };
}

// Wraps the outbox's sender so every real send tells us whether the server could be reached.
export function watchSender(send, report) {
  return async (...args) => {
    try {
      const result = await send(...args);
      report(![502, 503, 504].includes(result?.status));
      return result;
    } catch (error) {
      report(false);
      throw error;
    }
  };
}

// ---- what happened to a record the worker just made ----
// sent: the server accepted it within the wait. entry: the entry the outbox kept (state "failed" = refused).
// A record the server refuses is never described as "will send later".
export function outcomeFor({ sent, refused = false, status = null } = {}) {
  if (refused) return { kind: "refused", text: pair("refused"), tone: "bad" };
  if (sent) {
    return status === "needs_review"
      ? { kind: "saved", text: pair("saved_review"), tone: "warn", review: true }
      : { kind: "saved", text: pair("saved"), tone: "ok", review: false };
  }
  return { kind: "queued", text: pair("queued"), tone: "warn" };
}

// ---- the counter ----
export function todayLine(count, language = "hi") {
  if (!Number.isInteger(count) || count < 0) return language === "en" ? "Records completed today: no data yet" : "आज के रिकॉर्ड: अभी कोई जानकारी नहीं";
  return language === "en" ? `${count} ${count === 1 ? "record" : "records"} completed today` : `आज ${count} रिकॉर्ड पूरे हुए`;
}

// ---- QR codes ----
// Only a machine sticker (/s/{station}) is accepted. A code for another site, or any other text, is ignored.
export function stationFromQr(text, origin) {
  if (typeof text !== "string" || text.length > 300) return null;
  let url;
  try {
    url = new URL(text.trim(), origin || "https://invalid.example");
  } catch {
    return null;
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") return null;
  if (origin && url.origin !== origin) return null;
  const found = /^\/s\/([^/]+)\/?$/.exec(url.pathname);
  return found && STATION_ID.test(found[1]) ? found[1] : null;
}

export function stationFromPath(pathname) {
  const found = /^\/s\/([^/]+)\/?$/.exec(pathname || "");
  return found && STATION_ID.test(found[1]) ? found[1] : null;
}

// ---- the read-back, for any register ----
// schema is what fromStationApi() returns; values are the typed or spoken values. Returns one line per field.
export function readBack(schema, values) {
  const lines = [];
  for (const f of schema?.fields ?? []) {
    const raw = values?.[f.key];
    if (raw === undefined || raw === null || raw === "") continue;
    let text;
    if (f.type === "yes_no") text = raw === true || raw === "yes" || raw === "true" ? "हाँ · Yes" : "नहीं · No";
    else if (f.type === "choice") {
      const hit = f.choices.find((c) => c.value === raw);
      text = hit ? (hit.label_hi && hit.label_hi !== hit.label_en ? `${hit.label_hi} · ${hit.label_en}` : hit.label_en) : String(raw);
    } else text = f.unit ? `${raw} ${f.unit}` : String(raw);
    lines.push({ key: f.key, label_hi: f.label_hi, label_en: f.label_en, text });
  }
  return lines;
}

export function hasDialField(register) {
  return Boolean((register?.fields ?? []).some((f) => f.witness === "dial"));
}

export function dialFieldKey(register) {
  return (register?.fields ?? []).find((f) => f.witness === "dial")?.key ?? null;
}

// ---- what the Live socket said ----
// Turns one server message into a small plain description, or null when the screen has nothing to show for it.
export function interpretLive(message) {
  if (!message || typeof message !== "object") return null;
  switch (message.type) {
    case "transcript_in": return { kind: "heard", text: String(message.text ?? ""), finished: Boolean(message.finished) };
    case "transcript_out": return { kind: "reply", text: String(message.text ?? ""), finished: Boolean(message.finished) };
    case "draft":
      return { kind: "draft", status: message.status ?? null, values: message.fields ?? {}, say: sayText(message.say) };
    case "saved":
      return { kind: "saved", entry: message.row ?? null, values: message.row ?? {}, status: message.row?.needs_review ? "needs_review" : "saved" };
    case "flag": return { kind: "flag", text: String(message.message ?? "") };
    case "error":
      return message.error === "invalid_witness" ? { kind: "photo_expired" } : { kind: "error", text: String(message.message ?? "") };
    case "tool": return interpretTool(message);
    default: return null;
  }
}

function sayText(say) {
  return say ? String(say.hi || say.text || say.roman || "") : "";
}

function interpretTool(message) {
  const result = message.result ?? {};
  if (result.status === "discarded") return { kind: "discarded" };
  if ((message.name === "propose_record" || message.name === "confirm") && result.values && result.draft_id) {
    return { kind: "draft", status: result.status ?? null, values: result.values, say: sayText(result.say), ask: result.ask ?? null };
  }
  if (message.name === "save_record") {
    if (result.error) return { kind: "error", text: String(result.message ?? result.error) };
    if (result.register_id && result.id != null) {
      return { kind: "saved", entry: result, values: result.values ?? {}, status: result.status === "needs_review" ? "needs_review" : "saved" };
    }
  }
  return null;
}

// A draft the worker can answer Yes or No to (complete = every field is there).
export const needsConfirm = (draft) => Boolean(draft && (draft.status === "complete" || draft.status === "confirm_machine"));
export const notUnderstood = (draft) => Boolean(draft && (draft.status === "no_speech" || draft.status === "not_understood"));
