export function rms(x: Float32Array) {
  let sum = 0;
  for (const v of x) sum += v * v;
  return Math.sqrt(sum / (x.length || 1));
}
export class AudioSession {
  ctx = new AudioContext();
  stream?: MediaStream;
  source?: MediaStreamAudioSourceNode;
  processor?: AudioWorkletNode;
  queue = new Set<AudioBufferSourceNode>();
  until = 0;
  analyser = this.ctx.createAnalyser();
  meter = new Float32Array(512);
  constructor(
    public level: { current: number },
    public done: () => void,
  ) {
    this.analyser.fftSize = 512;
    this.analyser.connect(this.ctx.destination);
  }
  async capture(device: string, send: (x: ArrayBuffer) => void) {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        deviceId: device ? { exact: device } : undefined,
      },
    });
    if (this.ctx.state === "closed") {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    this.stream = stream;
    await this.ctx.audioWorklet.addModule("/capture.js");
    this.source = this.ctx.createMediaStreamSource(stream);
    const node = (this.processor = new AudioWorkletNode(this.ctx, "capture"));
    node.port.onmessage = (e) => {
      if (stream.getAudioTracks()[0]?.enabled) {
        send(e.data.buffer);
        if (!this.queue.size) this.level.current = e.data.level;
      }
    };
    this.source.connect(node);
    node.connect(this.ctx.destination);
  }
  mute(m: boolean) {
    this.stream?.getTracks().forEach((t) => (t.enabled = !m));
    this.level.current = 0;
  }
  play(raw: ArrayBuffer) {
    const x = new Int16Array(raw),
      buffer = this.ctx.createBuffer(1, x.length, 24000);
    const samples = buffer.getChannelData(0);
    for (let i = 0; i < x.length; i++) samples[i] = x[i] / 32768;
    const src = this.ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(this.analyser);
    const start = Math.max(this.ctx.currentTime + 0.015, this.until);
    this.until = start + buffer.duration;
    src.onended = () => {
      this.queue.delete(src);
      if (!this.queue.size) {
        this.level.current = 0;
        this.done();
      }
    };
    this.queue.add(src);
    src.start(start);
    if (this.queue.size === 1) this.measure();
  }
  measure = () => {
    if (!this.queue.size) return;
    this.analyser.getFloatTimeDomainData(this.meter);
    this.level.current = rms(this.meter);
    requestAnimationFrame(this.measure);
  };
  flush() {
    for (const s of this.queue) {
      s.onended = null;
      s.stop();
    }
    this.queue.clear();
    this.level.current = 0;
    this.until = 0;
  }
  close() {
    this.flush();
    this.stream?.getTracks().forEach((t) => t.stop());
    this.processor?.disconnect();
    this.source?.disconnect();
    void this.ctx.close();
  }
}
