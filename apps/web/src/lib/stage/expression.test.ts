import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import type { ExpressionTrack } from "./contract";
import { energyAt, expressionAt, lastOnset, meanEnergy, meanPitch, onsetPulse, type ExpressionPreset } from "./expression";
import { parseExpressionTrack } from "./manifest";
import { STAGE_PERSONAS } from "./personas";

const PUBLIC = fileURLToPath(new URL("../../../public", import.meta.url));

/** One second of silence, then a loud note an octave-half above the median, then a loud low note. */
const track: ExpressionTrack = {
  schema: "anyspeed.expression/1",
  hop_s: 0.02,
  energy: [...Array(50).fill(0), ...Array(100).fill(0.9), ...Array(100).fill(0.8)],
  pitch: [...Array(50).fill(null), ...Array(100).fill(0.5), ...Array(100).fill(-0.5)],
  onsets_s: [1.0, 3.0],
};
const preset: ExpressionPreset = {
  preset: "test", brow_pitch: 0.8, brow_energy: 0.2, brow_furrow: 0.4, eye_wide: 0.5, eye_squint: 0.3, lid_drop: 0.5,
  head_nod: 0.05, head_lift: 0.04, head_sway: 0.06, head_tilt: 0.06, sway_hz: 0.3, blink_every_s: [3, 5], idle_smile: 0.2,
};

describe("reading the track", () => {
  it("reads loudness between samples and nothing outside the clip", () => {
    const ramp: ExpressionTrack = { ...track, energy: [0, 1, 0], pitch: [null, null, null] };
    expect(energyAt(ramp, 0.01)).toBeCloseTo(0.5, 6);
    expect(energyAt(ramp, 0.02)).toBeCloseTo(1, 6);
    expect(energyAt(ramp, -1)).toBe(0);
    expect(energyAt(ramp, 5)).toBe(0);
  });

  it("averages loudness and melody over what was just sung", () => {
    expect(meanEnergy(track, 0.5, 0.2)).toBe(0);
    expect(meanEnergy(track, 2.0, 0.2)).toBeCloseTo(0.9, 6);
    expect(meanPitch(track, 2.0, 0.25)).toBeCloseTo(0.5, 6);
    expect(meanPitch(track, 4.0, 0.25)).toBeCloseTo(-0.5, 6);
    expect(meanPitch(track, 0.5, 0.25)).toBe(0);
    // just after the voice comes in, the melody eases in instead of jumping
    expect(meanPitch(track, 1.04, 0.25)).toBeGreaterThan(0);
    expect(meanPitch(track, 1.04, 0.25)).toBeLessThan(0.5);
  });

  it("finds note starts and pulses on them", () => {
    expect(lastOnset(track, 0.5)).toBeNull();
    expect(lastOnset(track, 1.0)).toBe(1.0);
    expect(lastOnset(track, 3.5)).toBe(3.0);
    expect(onsetPulse(track, 0.9)).toBe(0);
    expect(onsetPulse(track, 1.12)).toBeCloseTo(1, 6);
    expect(onsetPulse({ ...track, onsets_s: [0.3] }, 0.42)).toBe(0); // a "note" with no sound behind it
    expect(onsetPulse(track, 2.5)).toBeLessThan(0.01);
    // a second note before the first pulse has died away does not make the value jump
    const close: ExpressionTrack = { ...track, onsets_s: [1.0, 1.2] };
    for (let t = 0.9; t < 1.6; t += 0.001) expect(Math.abs(onsetPulse(close, t + 0.001) - onsetPulse(close, t))).toBeLessThan(0.02);
  });
});

describe("expressionAt", () => {
  it("rests when there is no track or no sound", () => {
    expect(expressionAt(null, 1, preset)).toEqual({ browInnerUp: 0, browOuterUp: 0, browDown: 0, eyeWide: 0, eyeSquint: 0, lidDrop: 0, head: [0, 0, 0] });
    const quiet = expressionAt(track, 0.5, preset);
    expect(quiet.browInnerUp).toBe(0);
    expect(quiet.head.every((a) => Math.abs(a) < 1e-9)).toBe(true);
  });

  it("lifts the brows and widens the eyes on a loud high note, furrows on a loud low one", () => {
    const high = expressionAt(track, 2.5, preset);
    const low = expressionAt(track, 4.5, preset);
    expect(high.browInnerUp).toBeGreaterThan(0.4);
    expect(high.eyeWide).toBeGreaterThan(0.15);
    expect(high.browDown).toBe(0);
    expect(low.browDown).toBeGreaterThan(0.1);
    expect(low.eyeWide).toBe(0);
    expect(high.head[2]).toBeGreaterThan(low.head[2]);
  });

  it("nods on the start of a note and lifts the chin while it is held", () => {
    const steady = { ...preset, head_sway: 0 };
    expect(expressionAt(track, 1.12, steady).head[0]).toBeGreaterThan(expressionAt(track, 2.5, steady).head[0]);
    expect(expressionAt(track, 2.5, steady).head[0]).toBeLessThan(0);
  });

  it("lowers the lids on a sustained loud note", () => {
    expect(expressionAt(track, 1.1, preset).lidDrop).toBeLessThan(0.05);
    expect(expressionAt(track, 2.5, preset).lidDrop).toBeGreaterThan(0.3);
  });

  it("keeps the head still and halves the face under reduced motion", () => {
    const full = expressionAt(track, 2.5, preset);
    const reduced = expressionAt(track, 2.5, preset, { reducedMotion: true });
    expect(reduced.head).toEqual([0, 0, 0]);
    expect(reduced.browInnerUp).toBeCloseTo(full.browInnerUp / 2, 6);
  });

  it("never drives the mouth: that belongs to the viseme track", () => {
    const keys = Object.keys(expressionAt(track, 2.5, preset));
    expect(keys.filter((k) => /mouth|jaw|viseme|smile/i.test(k))).toEqual([]);
  });

  it("stays in range and moves smoothly for every persona on every shipped sample", () => {
    const index = JSON.parse(readFileSync(`${PUBLIC}/stage/samples/index.json`, "utf8")) as { performances: string[] };
    for (const entry of index.performances) {
      const folder = entry.replace(/\/performance\.json$/, "");
      const sample = parseExpressionTrack(JSON.parse(readFileSync(`${PUBLIC}/stage/samples/${folder}/expression.json`, "utf8")));
      for (const { avatar } of STAGE_PERSONAS) {
        let previous = expressionAt(sample, 0, avatar.expression);
        for (let t = 0; t < sample.energy.length * sample.hop_s; t += 1 / 60) {
          const pose = expressionAt(sample, t, avatar.expression);
          for (const value of [pose.browInnerUp, pose.browOuterUp, pose.browDown, pose.eyeWide, pose.eyeSquint, pose.lidDrop]) {
            expect(value).toBeGreaterThanOrEqual(0);
            expect(value).toBeLessThanOrEqual(1);
          }
          for (let axis = 0; axis < 3; axis += 1) {
            expect(Math.abs(pose.head[axis])).toBeLessThan(0.2);
            // no more than about one degree between two frames at 60 frames a second
            expect(Math.abs(pose.head[axis] - previous.head[axis])).toBeLessThan(0.02);
          }
          previous = pose;
        }
      }
    }
  });

  it("gives each persona its own way of moving", () => {
    const poses = STAGE_PERSONAS.map(({ avatar }) => JSON.stringify(expressionAt(track, 2.5, avatar.expression)));
    expect(new Set(poses).size).toBe(STAGE_PERSONAS.length);
  });
});
