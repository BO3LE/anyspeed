import { describe, expect, it } from "vitest";
import type { ExpressionTrack, VisemeTrack } from "./contract";
import type { ExpressionPreset } from "./expression";
import { describeOrigin, safeLink } from "./origin";
import { createPerformer, stepPerformer, type PerformerInput } from "./performer";
import { MOUTH_LEAD_S, VISEME_INDEX, mouthAt } from "./visemes";

const visemes: VisemeTrack = { schema: "anyspeed.visemes/1", duration_s: 4, cues: [{ t: 0, v: "sil", w: 0 }, { t: 0.5, v: "aa", w: 1 }, { t: 3, v: "sil", w: 0 }] };
const expression: ExpressionTrack = {
  schema: "anyspeed.expression/1", hop_s: 0.02,
  energy: [...Array(25).fill(0), ...Array(125).fill(0.9), ...Array(50).fill(0)],
  pitch: [...Array(25).fill(null), ...Array(125).fill(0.4), ...Array(50).fill(null)],
  onsets_s: [0.5],
};
const preset: ExpressionPreset = {
  preset: "test", brow_pitch: 0.8, brow_energy: 0.2, brow_furrow: 0.4, eye_wide: 0.5, eye_squint: 0.3, lid_drop: 0.5,
  head_nod: 0.05, head_lift: 0.04, head_sway: 0.06, head_tilt: 0.06, sway_hz: 0.3, blink_every_s: [3, 5], idle_smile: 0.3,
};
const base: PerformerInput = { now: 0, mediaTime: 0, rate: 1, playing: false, visemes, expression, preset, seed: 1, reducedMotion: false };

/** Plays from `from` to `to` seconds at 60 frames a second and returns the last frame. */
function play(state: ReturnType<typeof createPerformer>, from: number, to: number, extra: Partial<PerformerInput> = {}) {
  let frame = stepPerformer(state, { ...base, ...extra, now: from * 1000, mediaTime: from, playing: true });
  for (let t = from; t <= to; t += 1 / 60) frame = stepPerformer(state, { ...base, ...extra, now: t * 1000, mediaTime: t, playing: true });
  return frame;
}

describe("stepPerformer", () => {
  it("rests with a closed mouth and the persona's smile before anything plays", () => {
    const frame = stepPerformer(createPerformer(), base);
    expect(frame.mouth[VISEME_INDEX.sil]).toBe(1);
    expect(frame.smile).toBe(0.3);
    expect(frame.blink).toBe(0);
    expect(frame.pose.head).toEqual([0, 0, 0]);
    expect(frame.settled).toBe(true);
  });

  it("draws exactly the track's mouth, a frame ahead, once it is singing", () => {
    const state = createPerformer();
    const frame = play(state, 0, 2);
    const expected = mouthAt(visemes, 2 + MOUTH_LEAD_S);
    expect(frame.mouth[VISEME_INDEX.aa]).toBeCloseTo(expected[VISEME_INDEX.aa], 2);
    expect(frame.mouth[VISEME_INDEX.aa]).toBeGreaterThan(0.99);
    expect(frame.smile).toBe(0); // the mouth belongs to the viseme track while it sings
    expect(frame.pose.browInnerUp).toBeGreaterThan(0.2);
    expect(frame.settled).toBe(false);
  });

  it("relaxes over a moment after pause, then reports that nothing more will change", () => {
    const state = createPerformer();
    play(state, 0, 2);
    const first = stepPerformer(state, { ...base, now: 2016, mediaTime: 2, playing: false });
    expect(first.mouth[VISEME_INDEX.aa]).toBeGreaterThan(0.5);
    expect(first.settled).toBe(false);
    let frame = first;
    let frames = 0;
    for (let now = 2032; !frame.settled && frames < 600; now += 16, frames += 1) frame = stepPerformer(state, { ...base, now, mediaTime: 2, playing: false });
    expect(frames).toBeLessThan(90); // under a second and a half
    expect(frame.mouth[VISEME_INDEX.aa]).toBe(0);
    expect(frame.mouth[VISEME_INDEX.sil]).toBe(1);
    expect(frame.pose.browInnerUp).toBe(0);
    expect(frame.blink).toBe(0);
    expect(frame.smile).toBe(0.3);
  });

  it("follows a seek at once", () => {
    const state = createPerformer();
    play(state, 0, 2);
    const frame = stepPerformer(state, { ...base, now: 2020, mediaTime: 3.5, playing: true });
    expect(frame.mouth[VISEME_INDEX.aa]).toBe(0);
  });

  it("keeps the head still and switches without easing under reduced motion", () => {
    const state = createPerformer();
    const frame = play(state, 0, 2, { reducedMotion: true });
    expect(frame.pose.head).toEqual([0, 0, 0]);
    expect(frame.mouth[VISEME_INDEX.aa]).toBeGreaterThan(0.99);
    const paused = stepPerformer(state, { ...base, reducedMotion: true, now: 2100, mediaTime: 2, playing: false });
    expect(paused.settled).toBe(true);
  });

  it("works with a mouth track alone", () => {
    const frame = play(createPerformer(), 0, 2, { expression: null });
    expect(frame.mouth[VISEME_INDEX.aa]).toBeGreaterThan(0.99);
    expect(frame.pose.browInnerUp).toBe(0);
  });
});

describe("describeOrigin", () => {
  it("never presents a mock or local performance as a voice conversion", () => {
    for (const origin of ["mock", "local"] as const) {
      const note = describeOrigin({ origin, provider: origin === "mock" ? "mock" : "local-dsp", attribution: null });
      expect(note.converted).toBe(false);
      expect(note.text).toMatch(/not a voice conversion/i);
      expect(note.attribution).toBeNull();
    }
  });

  it("credits ElevenLabs on everything it converted, even when the manifest forgot", () => {
    for (const origin of ["live", "cached"] as const) {
      const note = describeOrigin({ origin, provider: "elevenlabs", attribution: null });
      expect(note.converted).toBe(true);
      expect(note.attribution).toBe("Voice conversion: elevenlabs.io");
    }
  });

  it("only links to ordinary web addresses", () => {
    expect(safeLink("https://creativecommons.org/publicdomain/zero/1.0/")).toBe("https://creativecommons.org/publicdomain/zero/1.0/");
    expect(safeLink("javascript:alert(1)")).toBeNull();
    expect(safeLink("not a link")).toBeNull();
    expect(safeLink(null)).toBeNull();
  });
});
