import { describe, expect, it } from "vitest";
import { BLINK_S, blinkAt, blinkStart, hash01, lidArc } from "./blink";

describe("blinking", () => {
  it("is repeatable", () => {
    expect(hash01(7, 3)).toBe(hash01(7, 3));
    expect(hash01(7, 3)).not.toBe(hash01(8, 3));
    expect(blinkAt(12.34, 5, [3, 5])).toBe(blinkAt(12.34, 5, [3, 5]));
  });

  it("keeps every gap between two blinks inside the range", () => {
    for (const seed of [1, 2, 99]) {
      for (let k = 1; k < 400; k += 1) {
        const gap = blinkStart(k + 1, seed, 3, 5) - blinkStart(k, seed, 3, 5);
        expect(gap).toBeGreaterThanOrEqual(3 - 1e-9);
        expect(gap).toBeLessThanOrEqual(5 + 1e-9);
      }
    }
  });

  it("closes fully, stays in range, and is open most of the time", () => {
    let closed = 0;
    let peak = 0;
    const steps = 60 * 120;
    for (let i = 0; i < steps; i += 1) {
      const w = blinkAt(i / 60, 4, [3, 5]);
      expect(w).toBeGreaterThanOrEqual(0);
      expect(w).toBeLessThanOrEqual(1);
      peak = Math.max(peak, w);
      if (w > 0) closed += 1;
    }
    expect(peak).toBe(1);
    expect(closed / steps).toBeLessThan((BLINK_S / 3) * 1.1);
  });

  it("does not blink the moment the page opens", () => {
    for (let t = 0; t < 1; t += 0.01) expect(blinkAt(t, 1, [3, 5])).toBe(0);
  });

  it("differs between personas", () => {
    const times = (seed: number) => Array.from({ length: 5 }, (_, k) => blinkStart(k + 1, seed, 3, 5));
    expect(times(1)).not.toEqual(times(2));
  });

  it("asks for the lid's curve only in the middle of the movement", () => {
    expect(lidArc(0)).toBe(0);
    expect(lidArc(1)).toBe(0);
    expect(lidArc(0.5)).toBe(1);
  });
});
