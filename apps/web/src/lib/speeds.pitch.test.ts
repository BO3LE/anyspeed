import { describe, expect, it } from "vitest";
import {
  describePitch,
  formatPitch,
  isResampled,
  LINKED_MAX_SPEED,
  LINKED_MIN_SPEED,
  pitchToUnit,
  resamplePitch,
  resampleSpeed,
  roundPitch,
  unitToPitch,
} from "./speeds";

describe("pitch helpers", () => {
  it("formats and describes semitones", () => {
    expect(formatPitch(0)).toBe("0 st");
    expect(formatPitch(3)).toBe("+3 st");
    expect(formatPitch(-4)).toBe("-4 st");
    expect(formatPitch(-0.04)).toBe("0 st");
    expect(describePitch(0)).toBe("original pitch");
    expect(describePitch(1)).toBe("1 semitone higher");
    expect(describePitch(-3)).toBe("3 semitones lower");
  });

  it("maps -6..+6 onto the arc and back", () => {
    expect(pitchToUnit(-6)).toBe(0);
    expect(pitchToUnit(0)).toBe(0.5);
    expect(pitchToUnit(6)).toBe(1);
    expect(unitToPitch(0.75)).toBeCloseTo(3);
    expect(roundPitch(9)).toBe(6);
    expect(Object.is(roundPitch(-0.2), 0)).toBe(true);
  });

  it("couples speed and pitch like a record: 12·log2(speed)", () => {
    expect(resamplePitch(1)).toBe(0);
    expect(resamplePitch(1.35)).toBe(5);
    expect(resamplePitch(2 ** 0.25)).toBe(3);
    expect(resampleSpeed(12)).toBe(2);
    expect(resamplePitch(LINKED_MAX_SPEED)).toBe(6);
    expect(resamplePitch(LINKED_MIN_SPEED)).toBe(-6);
  });

  it("flags the resampled diagonal", () => {
    expect(isResampled(1.4, 6)).toBe(true);
    expect(isResampled(0.7, -6)).toBe(true);
    expect(isResampled(1.4, 2)).toBe(false);
  });
});
