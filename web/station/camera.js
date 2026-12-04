// Ephemeral dial view. Only the independent still upload can become a witness.
export function createCamera({ getContext, sendFrame, upload }) {
  const button = document.getElementById("show-dial");
  const view = document.getElementById("dial-view");
  const preview = document.getElementById("dial-preview");
  const message = document.getElementById("camera-message");
  let stream, opening = false, generation = 0, frameTimer, closeTimer;
  let record = 0, stillTimer;

  function close() {
    generation += 1;
    record += 1;
    clearTimeout(stillTimer);
    opening = false;
    clearInterval(frameTimer);
    clearTimeout(closeTimer);
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    preview.pause();
    preview.srcObject = null;
    view.hidden = true;
    button.textContent = "Show dial";
    button.setAttribute("aria-expanded", "false");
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

  async function open() {
    if (!getContext().enabled || opening || stream) return;
    const token = ++generation;
    opening = true;
    message.hidden = true;
    button.textContent = "Close dial view";
    button.setAttribute("aria-expanded", "true");
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: "environment" } });
      if (token !== generation || !getContext().enabled) {
        media.getTracks().forEach((track) => track.stop());
        return;
      }
      stream = media;
      preview.srcObject = media;
      view.hidden = false;
      await preview.play();
      if (token !== generation) return;
      opening = false;
      frameTimer = setInterval(() => {
        const image = canvas(768);
        if (image) sendFrame(image.toDataURL("image/jpeg", 0.8).split(",")[1]);
      }, 1000);
      closeTimer = setTimeout(close, 90000);
      stillTimer = setTimeout(takeStill, 1500);
    } catch {
      if (token !== generation) return;
      close();
      message.textContent = "Camera unavailable. Allow camera access to show the dial, or use Dial photo.";
      message.hidden = false;
    }
  }

  // One still per record, taken early so the slow dial check overlaps with speaking.
  function takeStill() {
    clearTimeout(stillTimer);
    if (!stream) return;
    const image = canvas(1600);
    if (!image) { stillTimer = setTimeout(takeStill, 500); return; }
    const token = generation, key = record;
    const isCurrent = () => token === generation && key === record;
    image.toBlob(async (file) => {
      if (!file || !isCurrent()) return;
      try {
        await upload(file, { isCurrent });
      } catch {
        // The shared witness uploader displays its normal retry message.
      }
    }, "image/jpeg", 1);
  }

  // A saved or discarded record while the preview stays open: take a fresh still for the next one.
  function recordEnded() {
    record += 1;
    if (stream) { clearTimeout(stillTimer); stillTimer = setTimeout(takeStill, 1500); }
  }

  button.addEventListener("click", () => stream || opening ? close() : open());
  refresh();
  return { close, refresh, recordEnded };
}
