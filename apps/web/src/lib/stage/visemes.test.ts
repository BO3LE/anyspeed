import { describe, expect, it } from "vitest";
import { VISEME_IDS, type VisemeTrack } from "./contract";
import { BLEND_S, OPENNESS, VISEME_INDEX, cueIndexAt, mouthAt, opennessOf } from "./visemes";

const track: VisemeTrack = {
  schema: "anyspeed.visemes/1",
  duration_s: 3,
  cues: [
    { t: 0, v: "sil", w: 0 },
    { t: 0.5, v: "aa", w: 0.8 },
    { t: 1.5, v: "U", w: 1 },
    { t: 1.52, v: "I", w: 1 }, // shorter than the cross-fade
    { t: 2.0, v: "sil", w: 0 },
    { t: 2.5, v: "O", w: 0.6 },
  ],
};
const sum = (w: Float32Array) => w.reduce((a, b) => a + b, 0);
const at = (t: number) => mouthAt(track, t);

describe("cueIndexAt", () => {
  it("finds the cue in force", () => {
    expect(cueIndexAt(track, -1)).toBe(0);
    expect(cueIndexAt(track, 0)).toBe(0);
    expect(cueIndexAt(track, 0.499)).toBe(0);
    expect(cueIndexAt(track, 0.5)).toBe(1);
    expect(cueIndexAt(track, 1.51)).toBe(2);
    expect(cueIndexAt(track, 99)).toBe(5);
  });
});

describe("mouthAt", () => {
  it("always gives weights that are in range and sum to one", () => {
    for (let t = -0.5; t < 3.5; t += 0.007) {
      const w = at(t);
      expect(sum(w)).toBeCloseTo(1, 5);
      for (const value of w) expect(value).toBeGreaterThanOrEqual(0);
    }
  });

  it("holds a cue at its own weight away from the boundaries", () => {
    const w = at(1.0);
    expect(w[VISEME_INDEX.aa]).toBeCloseTo(0.8, 6);
    expect(w[VISEME_INDEX.sil]).toBeCloseTo(0.2, 6);
    expect(at(0.2)[VISEME_INDEX.sil]).toBe(1);
  });

  it("is half-way exactly on the cue and starts moving before it", () => {
    expect(at(0.5)[VISEME_INDEX.aa]).toBeCloseTo(0.4, 6);
    expect(at(0.5 - BLEND_S / 2 - 0.001)[VISEME_INDEX.aa]).toBe(0);
    expect(at(0.5 - BLEND_S / 4)[VISEME_INDEX.aa]).toBeGreaterThan(0);
    expect(at(0.5 + BLEND_S / 2)[VISEME_INDEX.aa]).toBeCloseTo(0.8, 6);
  });

  it("moves in one direction through a cross-fade", () => {
    let previous = 0;
    for (let t = 0.44; t <= 0.56; t += 0.002) {
      const value = at(t)[VISEME_INDEX.aa];
      expect(value).toBeGreaterThanOrEqual(previous - 1e-9);
      previous = value;
    }
  });

  it("passes through a very short cue without reaching it fully", () => {
    let peak = 0;
    for (let t = 1.4; t < 1.7; t += 0.001) peak = Math.max(peak, at(t)[VISEME_INDEX.U]);
    expect(peak).toBeGreaterThan(0.05);
    expect(peak).toBeLessThan(0.6);
    expect(at(1.75)[VISEME_INDEX.I]).toBeCloseTo(1, 6);
  });

  it("closes the mouth at the end of the track", () => {
    expect(at(2.8)[VISEME_INDEX.O]).toBeCloseTo(0.6, 6);
    expect(at(3.0)[VISEME_INDEX.O]).toBeCloseTo(0.3, 6);
    expect(at(3.2)[VISEME_INDEX.sil]).toBe(1);
  });

  it("depends on the time alone, so seeking cannot leave a stale shape", () => {
    const first = Array.from(at(1.0));
    at(2.7);
    at(0.1);
    expect(Array.from(at(1.0))).toEqual(first);
  });

  it("can switch without blending", () => {
    expect(mouthAt(track, 0.4999, undefined, 0)[VISEME_INDEX.aa]).toBe(0);
    expect(mouthAt(track, 0.5, undefined, 0)[VISEME_INDEX.aa]).toBeCloseTo(0.8, 6);
  });

  it("reuses the buffer it is given", () => {
    const buffer = new Float32Array(VISEME_IDS.length);
    expect(mouthAt(track, 1.0, buffer)).toBe(buffer);
  });
});

describe("opennessOf", () => {
  it("is zero for a shut mouth and largest for aa", () => {
    expect(opennessOf(at(0.2))).toBe(0);
    expect(opennessOf(at(1.0))).toBeCloseTo(0.8 * OPENNESS.aa, 6);
    expect(Math.max(...Object.values(OPENNESS))).toBe(OPENNESS.aa);
  });
});
