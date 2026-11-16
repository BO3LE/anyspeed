import { describe, expect, it } from "vitest";
import { mixToMono, resampleSinc, rmsDb } from "./resample";
import { dominantHz, rms, sine, toneLevel } from "./testSignals";

describe("resampleSinc (JS fallback for the 8 kHz down-sampler)", () => {
  for (const from of [44100, 48000, 22050, 16000]) {
    it(`${from} → 8000 Hz keeps a 1 kHz tone at full level and pitch`, () => {
      const out = resampleSinc(sine(1000, from, 1), from, 8000);
      expect(out.length).toBe(8000);
      const mid = [1000, 7000] as const;
      expect(rms(out, ...mid)).toBeCloseTo(Math.SQRT1_2, 2);
      expect(dominantHz(out, 8000, 900, 1100, 5)).toBe(1000);
    });

    it(`${from} → 8000 Hz removes a 5 kHz tone instead of aliasing it to 3 kHz`, () => {
      const out = resampleSinc(sine(5000, from, 1), from, 8000);
      const aliased = toneLevel(out, 3000, 8000, 1000, 7000);
      expect(20 * Math.log10(aliased + 1e-12)).toBeLessThan(-60);
    });
  }

  it("passes 3.4 kHz (inside the 4 kHz band) nearly untouched", () => {
    const out = resampleSinc(sine(3400, 44100, 1), 44100, 8000);
    expect(20 * Math.log10(toneLevel(out, 3400, 8000, 1000, 7000))).toBeGreaterThan(-1);
  });

  it("keeps DC gain at exactly one, including at the edges", () => {
    const out = resampleSinc(new Float32Array(4410).fill(0.5), 44100, 8000);
    expect(Math.min(...out)).toBeCloseTo(0.5, 5);
    expect(Math.max(...out)).toBeCloseTo(0.5, 5);
  });

  it("can upsample and returns a copy at equal rates", () => {
    const x = sine(440, 8000, 0.5);
    expect(resampleSinc(x, 8000, 16000).length).toBe(8000);
    const same = resampleSinc(x, 8000, 8000);
    expect(same).not.toBe(x);
    expect(Array.from(same)).toEqual(Array.from(x));
  });
});

describe("mixToMono / rmsDb", () => {
  it("averages channels", () => {
    const mono = mixToMono([new Float32Array([1, 0, -1]), new Float32Array([0, 0, -1])]);
    expect(Array.from(mono)).toEqual([0.5, 0, -1]);
  });
  it("measures level in dBFS", () => {
    expect(rmsDb(sine(440, 8000, 1))).toBeCloseTo(-3.01, 1);
    expect(rmsDb(new Float32Array(100))).toBe(-Infinity);
  });
});
