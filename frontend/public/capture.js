// Downsample the microphone to 16 kHz PCM in 32 ms packets.
class Capture extends AudioWorkletProcessor {
  data = new Int16Array(512);
  phase = 0;
  index = 0;
  sum = 0;
  count = 0;
  square = 0;
  process(inputs) {
    for (const x of inputs[0]?.[0] ?? []) {
      this.sum += x;
      this.count++;
      this.phase += 16000;
      if (this.phase >= sampleRate) {
        this.phase -= sampleRate;
        const v = Math.max(-1, Math.min(1, this.sum / this.count));
        this.sum = this.count = 0;
        this.square += v * v;
        this.data[this.index++] = Math.round(32767 * v);
        if (this.index === 512) {
          const buffer = this.data.buffer;
          this.port.postMessage(
            { buffer, level: Math.sqrt(this.square / 512) },
            [buffer],
          );
          this.index = this.square = 0;
          this.data = new Int16Array(512);
        }
      }
    }
    return true;
  }
}
registerProcessor("capture", Capture);
