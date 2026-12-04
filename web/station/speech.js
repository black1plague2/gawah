// Browser speech for hold-to-talk recognition and read-back.
// listen() returns { done, stop, abort }; done resolves to { text, error }.
// Calibration knob (PRD section 8, risk 2): keep listening this long after release so the last
// word is not cut off. Lower it if the live test shows no cut-off.
const RELEASE_TAIL_MS = 600;
const MAX_MS = 15000;

const Recognition = () => window.SpeechRecognition || window.webkitSpeechRecognition;

export const canListen = () => Boolean(Recognition());

// Errors that mean the microphone cannot work here (refused, missing, offline, unsupported).
export const MIC_ERRORS = new Set(["not-allowed", "service-not-allowed", "audio-capture", "network", "language-not-supported"]);

/** Starts browser recognition. onWords(text) gets the running transcript as the browser reports it. */
export function listen(onWords, language = "hi-IN") {
  const rec = new (Recognition())();
  rec.lang = language;
  rec.continuous = true;
  rec.interimResults = true;
  let text = "";
  let error = null;
  rec.onresult = (e) => {
    text = [...e.results].map((r) => r[0].transcript).join(" ").replace(/\s+/g, " ").trim();
    onWords(text);
  };
  rec.onerror = (e) => { error = e.error; };
  const done = new Promise((resolve) => {
    rec.onend = () => { clearTimeout(cap); resolve({ text, error }); };
  });
  const cap = setTimeout(() => rec.stop(), MAX_MS);
  rec.start();
  return { done, stop: () => setTimeout(() => rec.stop(), RELEASE_TAIL_MS), abort: () => rec.abort() };
}

let voicesLoaded, speechGeneration = 0;
function loadVoices() {
  if (!("speechSynthesis" in window)) return Promise.resolve();
  voicesLoaded ??= new Promise((resolve) => {
    if (speechSynthesis.getVoices().length) return resolve();
    speechSynthesis.addEventListener("voiceschanged", resolve, { once: true });
    setTimeout(resolve, 1500);
  });
  return voicesLoaded;
}

/** Speaks the read-back using a browser voice for the selected language. */
export async function speak(text, language = "hi-IN") {
  stopSpeaking();
  return speakBrowser(text, language, speechGeneration);
}

async function speakBrowser(text, language, generation) {
  await loadVoices();
  if (generation !== speechGeneration) return false;
  const base = language.split("-")[0].toLowerCase();
  const voice = window.speechSynthesis?.getVoices().find((v) => v.lang.split(/[-_]/)[0].toLowerCase() === base);
  if (!voice) return false;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.voice = voice;
  u.lang = voice.lang;
  speechSynthesis.speak(u);
  return true;
}

export function stopSpeaking() {
  speechGeneration += 1;
  window.speechSynthesis?.cancel();
}
