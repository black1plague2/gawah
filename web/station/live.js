// One server-owned Live conversation. UI hooks receive the frozen live_protocol
// messages; transport and microphone failures return control to browser speech.
export const canCapture = () => Boolean(globalThis.isSecureContext && navigator.mediaDevices?.getUserMedia && globalThis.AudioWorkletNode);

// Average channels and integrate over each 16 kHz interval, as the mic worklet
// does. Pad only the final 20 ms frame; never send a short WebSocket frame.
function* clipFrames(buffer) {
  const channels = Array.from({ length: buffer.numberOfChannels }, (_, i) => buffer.getChannelData(i));
  const ratio = buffer.sampleRate / 16000;
  const length = Math.floor(buffer.length / ratio);
  let frame = new ArrayBuffer(640), view = new DataView(frame);
  for (let i = 0; i < length; i++) {
    const start = i * ratio, end = (i + 1) * ratio;
    let sum = 0;
    for (let j = Math.floor(start); j < Math.ceil(end); j++) {
      const weight = Math.min(end, j + 1) - Math.max(start, j);
      for (const channel of channels) sum += channel[j] * weight;
    }
    const value = Math.max(-1, Math.min(1, sum / ratio / channels.length));
    view.setInt16((i % 320) * 2, Math.max(-32768, Math.min(32767, Math.round(value * 32768))), true);
    if (i % 320 === 319) {
      yield frame;
      frame = new ArrayBuffer(640); view = new DataView(frame);
    }
  }
  if (length % 320) yield frame;
}

export function createLive({ station, language, onMessage, onFallback, onAudio = () => {} }) {
  let socket, connecting, context, stream, input, worklet, mute, capture, pendingWitness;
  let epoch = 0, responseTimer, nextPlayback = 0;
  const playing = new Set();

  function flush() {
    for (const source of playing) { source.onended = null; source.stop(); }
    playing.clear();
    nextPlayback = 0;
  }

  function close() {
    epoch += 1;
    clearTimeout(responseTimer);
    capture?.finish();
    capture = null;
    worklet?.disconnect(); input?.disconnect(); mute?.disconnect();
    stream?.getTracks().forEach((track) => track.stop());
    stream = input = worklet = mute = null;
    flush();
    if (context) context.close().catch(() => {});
    context = null;
    if (socket) {
      socket.onclose = socket.onerror = socket.onmessage = null;
      if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "end" }));
      socket.close();
    }
    socket = connecting = null;
  }

  function fail(message = "Gemini Live disconnected. Browser speech is ready; type or repeat your record. Check the dashboard before repeating a save.") {
    close();
    onFallback(message);
  }

  function waitForReply() {
    clearTimeout(responseTimer);
    responseTimer = setTimeout(() => fail("Gemini Live timed out. Browser speech is ready; type or repeat your record. Check the dashboard before repeating a save."), 45000);
  }

  function send(data) {
    if (socket?.readyState !== WebSocket.OPEN) throw new Error("Live socket is closed");
    if (socket.bufferedAmount > 1024 * 1024) throw new Error("Live connection is too slow");
    socket.send(data instanceof ArrayBuffer ? data : JSON.stringify(data));
  }

  async function audio() {
    if (!context) context = new (globalThis.AudioContext || globalThis.webkitAudioContext)();
    await context.resume();
  }

  function play(buffer) {
    if (!context || !buffer.byteLength || buffer.byteLength % 2) return;
    onAudio();
    const view = new DataView(buffer);
    const pcm = context.createBuffer(1, buffer.byteLength / 2, 24000);
    const channel = pcm.getChannelData(0);
    for (let i = 0; i < channel.length; i++) channel[i] = view.getInt16(i * 2, true) / 32768;
    const source = context.createBufferSource();
    source.buffer = pcm;
    source.connect(context.destination);
    source.onended = () => { playing.delete(source); source.disconnect(); };
    playing.add(source);
    const start = Math.max(context.currentTime, nextPlayback);
    source.start(start);
    nextPlayback = start + pcm.duration;
  }

  async function connect() {
    if (socket?.readyState === WebSocket.OPEN) return;
    if (connecting) return connecting;
    const token = epoch;
    const url = new URL("/ws/live", location.href);
    url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
    url.searchParams.set("station", station);
    url.searchParams.set("lang", language);
    const ws = socket = new WebSocket(url);
    ws.binaryType = "arraybuffer";
    connecting = new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("Live connection timed out")), 10000);
      ws.onopen = () => {
        clearTimeout(timer);
        if (pendingWitness) ws.send(JSON.stringify({ type: "witness", witness_id: pendingWitness }));
        resolve();
      };
      ws.onerror = () => { clearTimeout(timer); reject(new Error("Live connection failed")); if (token === epoch) fail(); };
      ws.onclose = () => { clearTimeout(timer); reject(new Error("Live connection closed")); if (token === epoch) fail(); };
      ws.onmessage = ({ data }) => {
        if (token !== epoch) return;
        try {
          if (data instanceof ArrayBuffer) { clearTimeout(responseTimer); play(data); return; }
          const message = JSON.parse(data);
          if (message.type === "error" && message.error !== "invalid_witness" && message.error !== "invalid_frame") { fail(); return; }
          if (message.type === "saved" || (message.type === "tool" && message.result?.status === "discarded") ||
              (message.type === "error" && message.error === "invalid_witness")) pendingWitness = null;
          clearTimeout(responseTimer);
          if (message.type === "interrupted") flush();
          onMessage(message);
        } catch { fail(); }
      };
    });
    await connecting;
  }

  async function text(value) {
    const token = epoch;
    try {
      await audio();
      await connect();
      if (token !== epoch) return;
      flush();
      send({ type: "text", text: value });
      waitForReply();
    } catch { if (token === epoch) fail(); }
  }

  async function sendFrame(frame) {
    send(frame);
    await new Promise((resolve) => setTimeout(resolve, 20));
  }

  async function tail(current) {
    // Exactly 500 ms of silence at the input clock, shared by mic and samples.
    for (let i = 0; i < 25 && current(); i++) await sendFrame(new ArrayBuffer(640));
    if (current()) { send({ type: "activity_end" }); waitForReply(); }
  }

  async function speakClip(url) {
    const token = epoch;
    const current = () => token === epoch;
    // Fetch/decode failures reject before an activity opens, so the caller may
    // safely use text. Transport failures use the normal fallback instead.
    await audio();
    const ctx = context;
    const response = await fetch(url);
    if (!response.ok) throw new Error("Sample clip could not be loaded");
    const decoded = await ctx.decodeAudioData(await response.arrayBuffer());
    if (!current()) return;
    try {
      await connect();
      if (!current()) return;
      flush();
      clearTimeout(responseTimer);
      send({ type: "activity_start" });
      for (const frame of clipFrames(decoded)) {
        if (!current()) return;
        await sendFrame(frame);
      }
      await tail(current);
    } catch { if (current()) fail(); }
  }

  function listen() {
    const token = epoch;
    let released = false, cancelled = false, started = false, finished = false;
    let resolve;
    const done = new Promise((r) => { resolve = r; });
    const finish = () => { if (!finished) { finished = true; resolve({ live: true }); } };
    capture = { finish };
    const current = () => !cancelled && token === epoch;
    (async () => {
      try {
        await audio();
        await connect();
        if (!current()) return;
        const ctx = context;
        const media = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true }, video: false });
        if (!current()) { media.getTracks().forEach((track) => track.stop()); return; }
        stream = media;
        await ctx.audioWorklet.addModule("/station/pcm-worklet.js");
        if (!current()) return;
        worklet = new AudioWorkletNode(ctx, "gawah-pcm");
        input = ctx.createMediaStreamSource(media);
        mute = ctx.createGain(); mute.gain.value = 0;
        worklet.connect(mute).connect(ctx.destination);
        input.connect(worklet);
        worklet.port.onmessage = ({ data }) => {
          if (!current()) return;
          try {
            if (data.stopped) {
              input?.disconnect(); worklet?.disconnect(); mute?.disconnect();
              media.getTracks().forEach((track) => track.stop());
              stream = input = worklet = mute = null;
              tail(current).catch(() => { if (current()) fail(); }).finally(finish);
            } else send(data);
          } catch { fail(); }
        };
        flush();
        clearTimeout(responseTimer);
        send({ type: "activity_start" });
        started = true;
        worklet.port.postMessage("start");
        if (released) worklet.port.postMessage("stop");
      } catch { if (current()) fail(); finish(); }
    })();
    return {
      done,
      stop() { if (released) return; released = true; if (started) worklet?.port.postMessage("stop"); },
      abort() { cancelled = true; close(); finish(); },
    };
  }

  // Retain the photo until the record is saved, discarded, or the ID rejected.
  function witness(id) {
    pendingWitness = id;
    if (socket?.readyState === WebSocket.OPEN) send({ type: "witness", witness_id: id });
  }

  // Dial-view guidance frames. Never queued: a frame with no open socket is dropped.
  function frame(jpegB64) {
    if (socket?.readyState === WebSocket.OPEN) {
      if (socket.bufferedAmount > 256 * 1024) return;
      send({ type: "frame", jpeg_b64: jpegB64 });
    } else if (!connecting) connect().catch(() => {});
  }

  return { text, listen, speakClip, close, flush, witness, frame };
}
