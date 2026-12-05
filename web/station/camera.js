// Ephemeral dial view. Only the independent still upload can become a witness.
const FRAME_SIDE = 768, STILL_SIDE = 1600, STILL_DELAY = 1500, FRAME_EVERY = 1000, AUTO_CLOSE = 90000;
// The server refuses frames over 150 KB of JPEG; stay well under it (base64 is 4/3 the size).
const MAX_FRAME_B64 = Math.floor(120 * 1024 * 4 / 3);
const QUALITIES = [0.8, 0.65, 0.5, 0.35];

export function createCamera({ getContext, sendFrame, upload }) {
  const button = document.getElementById("show-dial");
  const view = document.getElementById("dial-view");
  const preview = document.getElementById("dial-preview");
  const message = document.getElementById("camera-message");
  const status = document.getElementById("dial-status");
  const closeButton = document.getElementById("dial-close");
  let stream, opening = false, generation = 0, frameTimer, closeTimer;
  let record = 0, stillTimer, stillTaken = false;

  function note(text, kind = "error") {
    message.textContent = text;
    if (message.dataset) message.dataset.kind = kind;
    message.hidden = !text;
  }
  function setStatus(text, state = "live") {
    if (!status) return;
    status.textContent = text;
    if (status.dataset) status.dataset.state = state;
  }

  // reason: "user" for the worker's own close; otherwise why a view that was open is closing without the worker asking ("auto", "hidden", "ended"); shown once.
  function close(reason) {
    const wasOpen = Boolean(stream), used = stillTaken;
    generation += 1;
    record += 1;
    clearTimeout(stillTimer);
    opening = false;
    clearInterval(frameTimer);
    clearTimeout(closeTimer);
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    stillTaken = false;
    preview.pause();
    preview.srcObject = null;
    view.hidden = true;
    setStatus("");
    button.textContent = "Show dial";
    button.setAttribute("aria-expanded", "false");
    if (wasOpen && reason === "auto") note("Dial view closed after 90 seconds. Tap Show dial to open it again.", "info");
    else if (wasOpen && reason === "hidden") note("Dial view closed because the page was hidden. Tap Show dial to open it again.", "info");
    else if (wasOpen && reason === "ended") note("The camera stopped. Tap Show dial to open it again.", "info");
    else if (wasOpen && used && !reason) note("Dial view closed. Tap Show dial for the next reading.", "info");
    else if (reason === "user") note("");
  }

  function refresh() {
    button.hidden = !getContext().enabled;
    if (button.hidden && (stream || opening)) close();
  }

  function canvas(longestSide) {
    const width = preview.videoWidth, height = preview.videoHeight;
    if (!width || !height) return null;
    const scale = Math.min(1, longestSide / Math.max(width, height));
    const image = document.createElement("canvas");
    image.width = Math.round(width * scale);
    image.height = Math.round(height * scale);
    image.getContext("2d").drawImage(preview, 0, 0, image.width, image.height);
    return image;
  }

  // A guidance frame, always under the server cap: lower the quality, then the size, until it fits.
  function encodeFrame() {
    for (let side = FRAME_SIDE; side >= 384; side = Math.round(side / 1.5)) {
      const image = canvas(side);
      if (!image) return null;
      for (const quality of QUALITIES) {
        const data = image.toDataURL("image/jpeg", quality).split(",")[1];
        if (data && data.length <= MAX_FRAME_B64) return data;
      }
    }
    return null;
  }

  function sendOne() {
    if (!stream || document.hidden) return;
    const data = encodeFrame();
    if (data) sendFrame(data);
  }

  async function getStream() {
    const devices = navigator.mediaDevices;
    if (!devices?.getUserMedia) throw Object.assign(new Error("unsupported"), { name: "NotSupportedError" });
    try {
      return await devices.getUserMedia({ audio: false, video: { facingMode: "environment" } });
    } catch (err) {
      // No rear camera (a laptop, some tablets): take whichever camera there is. Denial is final.
      if (["OverconstrainedError", "NotFoundError", "TypeError"].includes(err?.name))
        return devices.getUserMedia({ audio: false, video: true });
      throw err;
    }
  }

  function failureText(err) {
    switch (err?.name) {
      case "NotAllowedError": case "SecurityError":
        return "Camera blocked. Allow camera access for this site in the browser, then tap Show dial again, or use Dial photo.";
      case "NotFoundError": case "OverconstrainedError":
        return "No camera found on this device. Use Dial photo instead.";
      case "NotReadableError": case "AbortError":
        return "The camera is busy in another app. Close it and tap Show dial again, or use Dial photo.";
      case "NotSupportedError":
        return "This browser cannot open the camera here (it needs a secure page). Use Dial photo instead.";
      default:
        return "Camera unavailable. Allow camera access to show the dial, or use Dial photo.";
    }
  }

  async function open() {
    if (!getContext().enabled || opening || stream) return;
    const token = ++generation;
    opening = true;
    note("");
    setStatus("");
    button.textContent = "Close dial view";
    button.setAttribute("aria-expanded", "true");
    try {
      const media = await getStream();
      if (token !== generation || !getContext().enabled) {
        media.getTracks().forEach((track) => track.stop());
        return;
      }
      stream = media;
      for (const track of media.getTracks()) track.addEventListener?.("ended", () => { if (stream === media) close("ended"); });
      preview.muted = true;
      preview.setAttribute("playsinline", "");
      preview.srcObject = media;
      view.hidden = false;
      setStatus("Live view. Sending pictures to Gemini.");
      await preview.play();
      if (token !== generation) return;
      opening = false;
      frameTimer = setInterval(sendOne, FRAME_EVERY);
      closeTimer = setTimeout(() => close("auto"), AUTO_CLOSE);
      stillTimer = setTimeout(takeStill, STILL_DELAY);
    } catch (err) {
      if (token !== generation) return;
      close("quiet");
      note(failureText(err));
    }
  }

  // One still per record, taken early so the slow dial check overlaps with speaking.
  function takeStill() {
    clearTimeout(stillTimer);
    if (!stream) return;
    if (document.hidden) { stillTimer = setTimeout(takeStill, 500); return; }
    const image = canvas(STILL_SIDE);
    if (!image) { stillTimer = setTimeout(takeStill, 500); return; }
    const token = generation, key = record;
    const isCurrent = () => token === generation && key === record;
    image.toBlob(async (file) => {
      if (!file || !isCurrent()) return;
      stillTaken = true;
      setStatus("Photo taken. Checking the dial...", "photo");
      try {
        await upload(file, { isCurrent });
      } catch {
        // The shared witness uploader displays its normal retry message.
      }
    }, "image/jpeg", 0.85);
  }

  // The station closes the camera on every save, discard and reset, so a still can never reach the
  // next record. This only re-arms a preview that somehow stayed open.
  function recordEnded() {
    record += 1;
    if (stream) {
      clearTimeout(stillTimer);
      stillTaken = false;
      setStatus("Live view. Sending pictures to Gemini.");
      stillTimer = setTimeout(takeStill, STILL_DELAY);
    }
  }

  button.addEventListener("click", () => stream || opening ? close("user") : open());
  closeButton?.addEventListener("click", () => close("user"));
  // Never keep the camera on in the background or after leaving the page.
  document.addEventListener?.("visibilitychange", () => { if (document.hidden && (stream || opening)) close("hidden"); });
  globalThis.addEventListener?.("pagehide", () => close("quiet"));
  refresh();
  return { close, refresh, recordEnded };
}
