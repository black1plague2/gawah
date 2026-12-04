// Integrate each input sample over a 16 kHz output interval. Fractional weights
// preserve the clock at both 44.1 and 48 kHz; frames are 20 ms, PCM16 little-endian.
class GawahPCM extends AudioWorkletProcessor {
  constructor() {
    super();
    this.active = false;
    this.reset();
    this.port.onmessage = ({ data }) => {
      if (data === "start") { this.reset(); this.active = true; }
      if (data === "stop") {
        this.active = false;
        if (this.index) this.emit(); // pad the final partial frame with silence
        this.port.postMessage({ stopped: true });
      }
    };
  }

  reset() {
    this.ratio = sampleRate / 16000;
    this.remaining = this.ratio;
    this.sum = 0;
    this.index = 0;
    this.frame = new ArrayBuffer(640);
    this.view = new DataView(this.frame);
  }

  emit() {
    this.port.postMessage(this.frame, [this.frame]);
    this.frame = new ArrayBuffer(640);
    this.view = new DataView(this.frame);
    this.index = 0;
  }

  process(inputs) {
    const samples = inputs[0]?.[0];
    if (!this.active || !samples) return true;
    for (const sample of samples) {
      let weight = 1;
      while (weight > 1e-9) {
        const take = Math.min(weight, this.remaining);
        this.sum += sample * take;
        this.remaining -= take;
        weight -= take;
        if (this.remaining < 1e-9) {
          const value = Math.max(-1, Math.min(1, this.sum / this.ratio));
          this.view.setInt16(this.index * 2, Math.max(-32768, Math.min(32767, Math.round(value * 32768))), true);
          if (++this.index === 320) this.emit();
          this.remaining = this.ratio;
          this.sum = 0;
        }
      }
    }
    return true;
  }
}

registerProcessor("gawah-pcm", GawahPCM);
