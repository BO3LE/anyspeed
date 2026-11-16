import { describe, expect, it } from "vitest";
import { clickTrack, dominantHz, medianClickGap, rms } from "./testSignals";
import { wsolaStretch } from "./wsola";

describe("wsolaStretch (fallback time-stretcher)", () => {
  for (const sampleRate of [8000, 44100]) {
    for (const speed of [0.5, 0.8, 1.35, 2]) {
      it(`${speed}× at ${sampleRate} Hz changes tempo but not pitch`, () => {
        const input = clickTrack(sampleRate, 6, 0.25);
        const out = wsolaStretch(input, sampleRate, speed);
        // Duration scales by 1/speed.
        expect(out.length).toBe(Math.round(input.length / speed));
        // Clicks are 1/speed further apart (within one analysis hop + search window).
        expect(medianClickGap(out, sampleRate)).toBeCloseTo(0.25 / speed, 1);
        // The 440 Hz tone is still at 440 Hz.
        expect(Math.abs(dominantHz(out, sampleRate, 400, 480, 2) - 440)).toBeLessThanOrEqual(2);
        // Level is preserved (no gaps or doubled segments).
        const mid = [Math.floor(out.length * 0.2), Math.floor(out.length * 0.8)] as const;
        expect(rms(out, ...mid)).toBeGreaterThan(0.17);
        expect(rms(out, ...mid)).toBeLessThan(0.3);
      });
    }
  }

  it("returns the input unchanged at 1×", () => {
    const input = clickTrack(8000, 2, 0.25);
    expect(Array.from(wsolaStretch(input, 8000, 1))).toEqual(Array.from(input));
  });

  it("handles clips shorter than one segment", () => {
    const out = wsolaStretch(new Float32Array(100).fill(0.1), 8000, 2);
    expect(out.length).toBe(50);
  });

  it("rejects non-positive speeds", () => {
    expect(() => wsolaStretch(new Float32Array(10), 8000, 0)).toThrow(RangeError);
  });
});
