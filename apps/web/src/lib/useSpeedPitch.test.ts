import { describe, expect, it } from "vitest";
import { withLinked, withPitch, withSpeed, type SpeedPitch } from "./useSpeedPitch";

const free: SpeedPitch = { speed: 1, pitchSt: 0, linked: false };

describe("speed / pitch coupling", () => {
  it("keeps them independent by default", () => {
    expect(withSpeed(free, 1.4)).toEqual({ speed: 1.4, pitchSt: 0, linked: false });
    expect(withPitch(free, 3)).toEqual({ speed: 1, pitchSt: 3, linked: false });
  });

  it("clamps each to its own range", () => {
    expect(withSpeed(free, 5).speed).toBe(2);
    expect(withPitch(free, -9).pitchSt).toBe(-6);
  });

  it("linked: speed sets pitch = round(12·log2 speed)", () => {
    const l = withLinked(free, true);
    expect(withSpeed(l, 1.35).pitchSt).toBe(5);
    expect(withSpeed(l, 0.8).pitchSt).toBe(-4);
  });

  it("linked: pitch sets speed = 2^(st/12)", () => {
    const l = withLinked(free, true);
    expect(withPitch(l, 6).speed).toBeCloseTo(1.41, 2);
    expect(withPitch(l, -3).speed).toBeCloseTo(0.84, 2);
  });

  it("linked: a speed beyond the pitch dial's reach stops at ±6 st", () => {
    const l = withLinked(free, true);
    expect(withSpeed(l, 2)).toMatchObject({ speed: 1.41, pitchSt: 6 });
    expect(withSpeed(l, 0.5)).toMatchObject({ speed: 0.71, pitchSt: -6 });
  });

  it("switching the link on adopts the current speed's pitch; off keeps both", () => {
    const on = withLinked({ speed: 1.35, pitchSt: -2, linked: false }, true);
    expect(on).toEqual({ speed: 1.35, pitchSt: 5, linked: true });
    expect(withLinked(on, false)).toEqual({ speed: 1.35, pitchSt: 5, linked: false });
  });
});
