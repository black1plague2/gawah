// HTTP photo engine. L4 preserves dial-photo, dial-file and witness-message hooks.
export function createWitness({ getContext, run, announce = () => {}, onUploaded = () => {} }) {
  const button = document.getElementById("dial-photo");
  const input = document.getElementById("dial-file");
  const message = document.getElementById("witness-message");
  let result = null;
  let generation = 0;
  let inFlight = false;

  function refresh() {
    const { spoken_c, enabled } = getContext();
    button.disabled = !enabled;
    if (!result) return;
    const unreadable = result.reading == null || !result.legible || !["C", "°C"].includes(result.unit) || spoken_c == null;
    const mismatch = !unreadable && Math.abs(result.reading - spoken_c) > 5;
    message.style.color = mismatch || unreadable ? "var(--danger)" : "inherit";
    message.style.fontWeight = mismatch || unreadable ? "700" : "400";
    message.textContent = unreadable
      ? "Dial saaf nahi dikh raha. Supervisor dekhega."
      : mismatch
        ? `Dial ${result.reading} dikha raha hai, aapne ${spoken_c} bola. Supervisor dekhega.`
        : `Dial ${result.reading} °C dikha raha hai. Temperature milta hai.`;
    message.hidden = false;
  }

  button.addEventListener("click", () => {
    if (getContext().enabled) input.click();
  });
  input.addEventListener("change", () => {
    const file = input.files?.[0];
    input.value = "";
    if (!file || !getContext().enabled) return;
    const current = ++generation;
    inFlight = true;
    result = null;
    run(async () => {
      message.hidden = false;
      message.style.color = "inherit";
      message.textContent = "Dial padh rahe hain…";
      const context = getContext();
      const body = new FormData();
      body.append("file", file);
      body.append("station_id", context.station_id);
      if (context.spoken_c != null) body.append("spoken_c", context.spoken_c);
      try {
        const response = await fetch("/api/witness", { method: "POST", body });
        const data = await response.json();
        if (!response.ok) throw Object.assign(new Error(data.message || "Photo upload failed"), { status: response.status });
        if (current !== generation) return; // the record closed meanwhile: drop() already said so
        inFlight = false;
        result = data;
        onUploaded(data);
        refresh();
        if (getContext().engine !== "live" && (data.status === "mismatch" || data.status === "unreadable")) {
          announce(message.textContent);
        }
      } catch (error) {
        if (current === generation) {
          inFlight = false;
          message.textContent = "Dial photo nahi padh sake. Dobara photo lein.";
          message.style.color = "var(--danger)";
        }
        throw error;
      }
    });
  });
  return {
    refresh,
    fields: () => result ? { witness_id: result.witness_id } : {},
    // The record was saved or discarded: an upload still in flight belongs to it and must never be used.
    drop(reason) {
      generation += 1;
      result = null;
      if (!inFlight) return;
      inFlight = false;
      message.style.color = "inherit";
      message.textContent = `Dial photo was not used: the record was already ${reason}`;
      message.hidden = false;
    },
    reset() {
      generation += 1;
      inFlight = false;
      result = null;
      message.hidden = true;
      refresh();
    },
  };
}
