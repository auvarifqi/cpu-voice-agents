import { describe, it, expect } from "vitest";
import { rms, AudioSession } from "./audio";
describe("audio", () => {
  it("measures silence and constant volume", () => {
    expect(rms(new Float32Array(0))).toBe(0);
    expect(rms(new Float32Array([-0.5, 0.5]))).toBe(0.5);
  });
  it("interrupts all queued sources without emitting stale completions", () => {
    let stopped = 0;
    const sources = [0, 1].map(() => ({
      stop: () => stopped++,
      onended: () => {
        throw Error("stale");
      },
    }));
    const player = {
      level: { current: 0.4 },
      queue: new Set(sources),
      until: 10,
    };
    AudioSession.prototype.flush.call(player);
    expect(stopped).toBe(2);
    expect(player.until).toBe(0);
    expect(player.queue.size).toBe(0);
    expect(sources[0].onended).toBeNull();
  });
});
