import { describe, expect, it } from "vitest";
import { describeSpeed, formatSpeed, PAPER_SPEEDS, speedToUnit, unitToSpeed } from "./speeds";

describe("speed helpers", () => {
  it("maps 0.5×..2× onto 0..1 on a log scale centred at 1×", () => {
    expect(speedToUnit(0.5)).toBeCloseTo(0);
    expect(speedToUnit(1)).toBeCloseTo(0.5);
    expect(speedToUnit(2)).toBeCloseTo(1);
    for (const s of PAPER_SPEEDS) expect(unitToSpeed(speedToUnit(s))).toBeCloseTo(s, 6);
  });

  it("describes speeds in words that agree with the printed number", () => {
    expect(formatSpeed(1.3549)).toBe("1.35×");
    expect(describeSpeed(1.3549)).toBe("35% faster");
    // The words are always derived from the two decimals that are printed.
    for (let s = 0.5; s <= 2; s += 0.0007) {
      const shown = Number(formatSpeed(s).replace("×", ""));
      const words = describeSpeed(s);
      const pct = Math.round(Math.abs(shown - 1) * 100);
      if (words === "original speed") expect(Math.abs(shown - 1)).toBeLessThanOrEqual(0.015 + 1e-9);
      else expect(words).toBe(`${pct}% ${shown > 1 ? "faster" : "slower"}`);
    }
    expect(describeSpeed(0.8)).toBe("20% slower");
    expect(describeSpeed(1.01)).toBe("original speed");
    expect(describeSpeed(2)).toBe("100% faster");
    expect(describeSpeed(0.5)).toBe("50% slower");
  });

  it("lists the paper's 15 factors", () => {
    expect(PAPER_SPEEDS).toHaveLength(15);
    expect(PAPER_SPEEDS[0]).toBe(0.5);
    expect(PAPER_SPEEDS[14]).toBe(2);
  });
});
