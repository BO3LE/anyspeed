import { describe, expect, it } from "vitest";
import { timeStretch } from "./stretch";

const SR = 8000;

/** Frequency from rising zero crossings of a pure tone. */
function frequency(x: Float32Array, from = 0.3, to = 1.5): number {
  const a = Math.floor(from * SR);
  const b = Math.min(x.length, Math.floor(to * SR));
  let crossings = 0;
  for (let i = a + 1; i < b; i++) if (x[i - 1] < 0 && x[i] >= 0) crossings++;
  return crossings / ((b - a) / SR);
}

function tone(hz: number, seconds = 2): Float32Array {
  return Float32Array.from({ length: SR * seconds }, (_, i) => 0.5 * Math.sin((2 * Math.PI * hz * i) / SR));
}

describe("timeStretch with a pitch shift (WSOLA path)", () => {
  it("shifts +12 st to double the frequency and keeps the length at 1×", async () => {
    const r = await timeStretch(tone(440), SR, 1, { forceWsola: true, pitchSt: 12 });
    expect(r.method).not.toBe("none");
    expect(frequency(r.samples)).toBeGreaterThan(870);
    expect(frequency(r.samples)).toBeLessThan(890);
    expect(Math.abs(r.samples.length - SR * 2)).toBeLessThan(SR * 0.2);
  });

  it("changes tempo and pitch independently: 2× faster and -12 st", async () => {
    const r = await timeStretch(tone(440, 4), SR, 2, { forceWsola: true, pitchSt: -12 });
    expect(frequency(r.samples, 0.2, 1.5)).toBeGreaterThan(215);
    expect(frequency(r.samples, 0.2, 1.5)).toBeLessThan(225);
    expect(Math.abs(r.samples.length - SR * 2)).toBeLessThan(SR * 0.2);
  });

  it("is a no-op at 1× and 0 st", async () => {
    const x = tone(440);
    expect((await timeStretch(x, SR, 1, { forceWsola: true })).method).toBe("none");
  });
});
