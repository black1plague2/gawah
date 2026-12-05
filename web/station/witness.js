// HTTP photo engine. L4 preserves dial-photo, dial-file and witness-message hooks.
export function createWitness({ getContext, run, announce = () => {}, onUploaded = () => {}, onChange = () => {}, slowAfter = 60000, timeoutMs = 60000 }) {
  const button = document.getElementById("dial-photo");
  const input = document.getElementById("dial-file");
  const message = document.getElementById("witness-message");
  const tone = value => { if (message?.dataset) message.dataset.tone = value; }; // the CSS colours the result box
  let result = null;
  let generation = 0;
  let pending = false, slow = false, slowTimer, tickTimer, elapsed = 0, abortTimer;
  const waitText = () => `Gemini is reading the dial… usually 15–30 s. You can keep talking. (${elapsed} s)`;
  const TIMEOUT_TEXT = "Dial check timed out. Take the photo again.";

  function settle() {
    pending = slow = false;
    clearTimeout(slowTimer);
    clearInterval(tickTimer);
    clearTimeout(abortTimer);
    message.setAttribute?.("aria-live", "polite");
    onChange();
  }

  function refresh() {
    const { spoken_c, enabled, engine } = getContext();
    button.disabled = !enabled;
    if (pending) {
      message.hidden = false;
      message.style.color = "inherit";
      tone("wait");
      message.textContent = slow ? "Dial check is slow; you can save without it" : waitText();
      return;
    }
    if (!result) return;
    const early = engine === "live" && spoken_c == null;
    const unreadable = result.reading == null || !result.legible || !["C", "°C"].includes(result.unit) || (spoken_c == null && !early);
    const mismatch = !unreadable && Math.abs(result.reading - spoken_c) > 5;
    message.style.color = mismatch || unreadable ? "var(--danger)" : "inherit";
    tone(mismatch || unreadable ? "bad" : "ok");
    message.style.fontWeight = mismatch || unreadable ? "700" : "400";
    message.textContent = unreadable
      ? "Dial saaf nahi dikh raha. Supervisor dekhega."
      : early
        ? "Dial photo mil gaya."
      : mismatch
        ? `Dial ${result.reading} dikha raha hai, aapne ${spoken_c} bola. Supervisor dekhega.`
        : `Dial ${result.reading} °C dikha raha hai. Temperature milta hai.`;
    message.hidden = false;
  }

  button.addEventListener("click", () => {
    if (getContext().enabled) input.click();
  });
  async function upload(file, { isCurrent = () => true } = {}) {
    if (!isCurrent()) return;
    const current = ++generation;
    result = null;
    pending = true;
    slow = false;
    clearTimeout(slowTimer);
    slowTimer = setTimeout(() => { if (current === generation) { slow = true; refresh(); onChange(); } }, slowAfter);
    slowTimer?.unref?.();
    message.hidden = false;
    message.style.color = "inherit";
    tone("wait");
    elapsed = 0;
    message.textContent = waitText();
    // The box is role=status aria-live=polite: the line above is announced once, then ticks stay silent.
    message.setAttribute?.("aria-live", "off");
    clearInterval(tickTimer);
    tickTimer = setInterval(() => { elapsed += 1; if (current === generation && pending && !slow) message.textContent = waitText(); }, 1000);
    tickTimer?.unref?.();
    onChange();
    const context = getContext();
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    clearTimeout(abortTimer);
    abortTimer = setTimeout(() => controller?.abort(), timeoutMs);
    abortTimer?.unref?.();
    const body = new FormData();
    body.append("file", file);
    body.append("station_id", context.station_id);
    if (context.spoken_c != null) body.append("spoken_c", context.spoken_c);
    try {
      const response = await fetch("/api/witness", { method: "POST", body, ...(controller ? { signal: controller.signal } : {}) });
      const data = await response.json();
      if (!response.ok) throw Object.assign(new Error(data.message || "Photo upload failed"), { status: response.status });
      if (current !== generation) return;
      if (!isCurrent()) { settle(); message.hidden = true; return; }
      result = data;
      settle();
      onUploaded(data);
      refresh();
      if (getContext().engine !== "live" && (data.status === "mismatch" || data.status === "unreadable")) {
        announce(message.textContent);
      }
    } catch (error) {
      if (current === generation) settle();
      if (current === generation && isCurrent()) {
        const timedOut = error?.name === "AbortError" || error?.status === 504;
        message.textContent = timedOut ? TIMEOUT_TEXT : "Dial photo nahi padh sake. Dobara photo lein.";
        message.style.color = "var(--danger)";
        tone("bad");
      }
      throw error;
    }
  }

  input.addEventListener("change", () => {
    const file = input.files?.[0];
    input.value = "";
    if (!file || !getContext().enabled) return;
    run(() => upload(file));
  });
  return {
    refresh,
    upload,
    // Live only: Haan waits for an in-flight dial check, for at most `slowAfter` ms.
    blocking: () => pending && !slow && getContext().engine === "live",
    fields: () => result ? { witness_id: result.witness_id } : {},
    // The record ended (saved or discarded) while a check was still running: the late photo
    // must never reach any later record.
    endRecord(reason = "discarded") {
      if (!pending) return;
      generation += 1;
      settle();
      message.hidden = false;
      message.style.color = "inherit";
      message.textContent = `Dial photo was not used: the record was already ${reason}`;
    },
    // Same guarantee under the FIX lane's name: also forget a finished result of the closed record.
    drop(reason) {
      this.endRecord(reason);
      generation += 1;
      result = null;
    },
    reset(reason = "discarded") {
      const abandoned = pending;
      generation += 1;
      result = null;
      if (pending) settle();
      if (abandoned) {
        message.hidden = false;
        message.style.color = "inherit";
        message.textContent = `Dial photo was not used: the record was already ${reason}`;
      } else message.hidden = true;
      refresh();
    },
  };
}
