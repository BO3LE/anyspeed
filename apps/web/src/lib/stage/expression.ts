/**
 * From an ExpressionTrack and a time to what the brows, eyes and head do.
 *
 * The mouth is not touched here: mouth shapes come from the VisemeTrack alone (see visemes.ts).
 * Like the mouth, the pose depends only on the time asked for, so it does not change with the frame rate.
 * Each persona has a preset (personas/<id>/avatar.json) saying how strongly it reacts.
 */
import type { ExpressionTrack } from "./contract";

/** How one persona carries a performance. Angles in radians, weights 0..1. Keys as in avatar.json. */
export interface ExpressionPreset {
  /** A name for people; the numbers are what counts. */
  preset: string;
  /** Inner brows rise this much per octave the melody is above the clip's median. */
  brow_pitch: number;
  /** Brows rise this much at full loudness. */
  brow_energy: number;
  /** Brows draw down this much on loud notes below the median. */
  brow_furrow: number;
  /** Eyes widen this much on loud high notes. */
  eye_wide: number;
  /** Eyes narrow this much with loudness. */
  eye_squint: number;
  /** Lids lower this much on sustained loud notes (singing with the eyes half closed). */
  lid_drop: number;
  /** The head dips this far on the start of a note. */
  head_nod: number;
  /** The chin lifts this far at full loudness. */
  head_lift: number;
  /** The head turns this far to either side, slowly. */
  head_sway: number;
  /** The head leans this far per octave of melody. */
  head_tilt: number;
  /** Turns per second of the slow sway. */
  sway_hz: number;
  /** Shortest and longest gap between blinks, seconds. */
  blink_every_s: [number, number];
  /** A resting smile while nothing is playing. */
  idle_smile: number;
}

export interface ExpressionPose {
  browInnerUp: number;
  browOuterUp: number;
  browDown: number;
  eyeWide: number;
  eyeSquint: number;
  /** Extra lid closure on top of blinking. */
  lidDrop: number;
  /** Head rotation: x nods (positive is chin down), y turns (positive is towards the character's left), z leans. */
  head: [number, number, number];
}

export const REST_POSE: ExpressionPose = Object.freeze({
  browInnerUp: 0, browOuterUp: 0, browDown: 0, eyeWide: 0, eyeSquint: 0, lidDrop: 0, head: [0, 0, 0],
}) as ExpressionPose;

const clamp01 = (x: number) => (x <= 0 ? 0 : x >= 1 ? 1 : x);
const smooth = (e0: number, e1: number, x: number) => {
  const t = clamp01((x - e0) / (e1 - e0));
  return t * t * (3 - 2 * t);
};

/** Loudness at `t` (0..1), read between the two nearest samples. */
export function energyAt(track: ExpressionTrack, t: number): number {
  const n = track.energy.length;
  if (n === 0 || t < 0) return 0;
  const x = t / track.hop_s;
  const i = Math.floor(x);
  if (i >= n - 1) return i === n - 1 ? track.energy[n - 1] : 0;
  const f = x - i;
  return track.energy[i] * (1 - f) + track.energy[i + 1] * f;
}

/** Mean loudness over the `window` seconds up to `t`: what the face follows, so it does not twitch. */
export function meanEnergy(track: ExpressionTrack, t: number, window: number): number {
  const steps = Math.max(1, Math.round(window / track.hop_s));
  let sum = 0;
  for (let k = 0; k <= steps; k += 1) sum += energyAt(track, t - (k * window) / steps);
  return sum / (steps + 1);
}

/**
 * The melody around `t` in octaves from the clip's median (-1..1): the mean of the voiced samples in the
 * `window` seconds up to `t`, fading to 0 when the voice has been silent for the whole window.
 */
export function meanPitch(track: ExpressionTrack, t: number, window: number): number {
  const n = track.pitch.length;
  if (n === 0) return 0;
  const hi = Math.min(n - 1, Math.floor(t / track.hop_s));
  const lo = Math.max(0, Math.ceil((t - window) / track.hop_s));
  let sum = 0;
  let voiced = 0;
  for (let i = lo; i <= hi; i += 1) {
    const p = track.pitch[i];
    if (p !== null) {
      sum += p;
      voiced += 1;
    }
  }
  const total = hi - lo + 1;
  return voiced === 0 || total <= 0 ? 0 : (sum / voiced) * Math.min(1, (2 * voiced) / total);
}

/** The latest note start at or before `t`, or null. */
export function lastOnset(track: ExpressionTrack, t: number): number | null {
  const onsets = track.onsets_s;
  let lo = 0;
  let hi = onsets.length - 1;
  if (hi < 0 || onsets[0] > t) return null;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (onsets[mid] <= t) lo = mid;
    else hi = mid - 1;
  }
  return onsets[lo];
}

const PULSE_RISE_S = 0.12;
const PULSE_FALL_S = 0.16;

function pulseOf(x: number): number {
  return x < 0 ? 0 : x < PULSE_RISE_S ? smooth(0, PULSE_RISE_S, x) : Math.exp(-(x - PULSE_RISE_S) / PULSE_FALL_S);
}

/** How much a note start counts: nothing for a start with no sound behind it, fully for a sung note. */
function onsetWeight(track: ExpressionTrack, onset: number): number {
  return smooth(0.02, 0.2, meanEnergy(track, onset + 0.15, 0.15));
}

/**
 * 0..1: rises just after a note starts and dies away over about a third of a second, scaled by how loud
 * the note turns out to be. When the next note starts before that, the old pulse carries on until the new
 * one passes it, so the value never jumps.
 */
export function onsetPulse(track: ExpressionTrack, t: number): number {
  const onsets = track.onsets_s;
  let lo = 0;
  let hi = onsets.length - 1;
  if (hi < 0 || onsets[0] > t) return 0;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (onsets[mid] <= t) lo = mid;
    else hi = mid - 1;
  }
  const latest = pulseOf(t - onsets[lo]) * onsetWeight(track, onsets[lo]);
  if (lo === 0) return latest;
  const since = t - onsets[lo - 1];
  const earlier = since < PULSE_RISE_S ? 0 : Math.exp(-(since - PULSE_RISE_S) / PULSE_FALL_S) * onsetWeight(track, onsets[lo - 1]);
  return Math.max(latest, earlier);
}

export interface ExpressionOptions {
  /** With reduced motion the head stays still and the face moves half as much. */
  reducedMotion?: boolean;
}

/** The pose at time `t` of a performance. With no track there is nothing to react to: the rest pose. */
export function expressionAt(track: ExpressionTrack | null, t: number, preset: ExpressionPreset, options: ExpressionOptions = {}): ExpressionPose {
  if (!track) return { ...REST_POSE, head: [0, 0, 0] };
  const face = options.reducedMotion ? 0.5 : 1;

  const energy = meanEnergy(track, t, 0.18);
  const sustained = meanEnergy(track, t, 0.7);
  const pitch = meanPitch(track, t, 0.25);
  const up = Math.max(0, pitch);
  const down = Math.max(0, -pitch);
  const pulse = onsetPulse(track, t);
  const live = smooth(0.02, 0.15, sustained); // the body only moves while there is singing

  const browInnerUp = clamp01(face * (preset.brow_pitch * up * (0.4 + 0.6 * energy) + preset.brow_energy * energy));
  const browOuterUp = clamp01(face * 0.6 * preset.brow_pitch * up * energy);
  const browDown = clamp01(face * preset.brow_furrow * down * energy);
  const eyeWide = clamp01(face * preset.eye_wide * up * energy);
  const lidDrop = clamp01(face * preset.lid_drop * smooth(0.5, 0.85, sustained));
  const eyeSquint = clamp01(face * preset.eye_squint * energy * (1 - eyeWide));

  const turn = 2 * Math.PI * preset.sway_hz * t;
  const head: [number, number, number] = options.reducedMotion
    ? [0, 0, 0]
    : [
        preset.head_nod * pulse - preset.head_lift * energy,
        preset.head_sway * Math.sin(turn) * (0.35 + 0.65 * energy) * live,
        preset.head_tilt * pitch * (0.5 + 0.5 * energy) + 0.3 * preset.head_sway * Math.sin(turn * 0.5 + 1.3) * live,
      ];
  return { browInnerUp, browOuterUp, browDown, eyeWide, eyeSquint, lidDrop, head };
}
