/**
 * From a VisemeTrack and a time to the weight of each mouth shape.
 *
 * A cue holds until the next one. The mouth cannot jump, so around every cue time the two shapes
 * cross-fade over BLEND_S, centred on the cue: the mouth starts moving just before the sound changes
 * (as mouths do) and is half-way exactly on the cue. The result depends only on the time asked for,
 * never on earlier frames, so it is identical at any frame rate and after any seek.
 */
import { VISEME_IDS, type VisemeId, type VisemeTrack } from "./contract";

/** Length of the cross-fade between two cues, seconds. */
export const BLEND_S = 0.09;
/** The mouth is drawn this far ahead of the audio clock, to cover the frame it takes to reach the screen. */
export const MOUTH_LEAD_S = 0.02;

export const VISEME_COUNT = VISEME_IDS.length;
export const VISEME_INDEX = Object.fromEntries(VISEME_IDS.map((id, i) => [id, i])) as Record<VisemeId, number>;
const SIL = VISEME_INDEX.sil;

/**
 * How far each shape opens the jaw, 0..1. Mirrors the `jaw` values of VISEME_POSES in
 * assets/avatars/avatarlib/face.py; used to measure timing, not to draw.
 */
export const OPENNESS: Record<VisemeId, number> = {
  sil: 0, PP: 0, FF: 0.05, TH: 0.16, DD: 0.13, kk: 0.22, CH: 0.12, SS: 0.05, nn: 0.11, RR: 0.15, aa: 0.86, E: 0.46, I: 0.22, O: 0.56, U: 0.24,
};

function smooth01(x: number): number {
  const t = x <= 0 ? 0 : x >= 1 ? 1 : x;
  return t * t * (3 - 2 * t);
}

/** Index of the cue in force at `t` (the last one whose time is not after `t`); 0 before the first. */
export function cueIndexAt(track: VisemeTrack, t: number): number {
  const cues = track.cues;
  let lo = 0;
  let hi = cues.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (cues[mid].t <= t) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}

/**
 * Weights of the 15 mouth shapes at time `t`, written into `out` (indexed like VISEME_IDS) and returned.
 * They sum to 1; `sil` takes whatever the other shapes leave. After the end of the track the mouth is closed.
 */
export function mouthAt(track: VisemeTrack, t: number, out: Float32Array = new Float32Array(VISEME_COUNT), blend: number = BLEND_S): Float32Array {
  out.fill(0);
  const cues = track.cues;
  const n = cues.length;
  const half = blend / 2;
  // Time at which cue j starts, with one more boundary at the end of the track (back to silence).
  const startOf = (j: number) => (j < n ? cues[j].t : track.duration_s);
  // How far the cross-fade into cue j has got: 0 before it, 1 after it. Cue 0 has always been there.
  const arrived = (j: number) => (j <= 0 ? 1 : blend <= 0 ? (t >= startOf(j) ? 1 : 0) : smooth01((t - startOf(j) + half) / blend));

  let first = t >= track.duration_s ? n : cueIndexAt(track, t);
  let last = first;
  while (first > 0 && arrived(first) < 1) first -= 1;
  while (last < n && arrived(last + 1) > 0) last += 1;

  let shaped = 0;
  for (let j = first; j <= last; j += 1) {
    const presence = arrived(j) - (j < n ? arrived(j + 1) : 0);
    if (presence <= 0 || j >= n) continue;
    const cue = cues[j];
    const index = VISEME_INDEX[cue.v];
    if (index === SIL) continue;
    const weight = presence * cue.w;
    out[index] += weight;
    shaped += weight;
  }
  out[SIL] = Math.max(0, 1 - shaped);
  return out;
}

/** One number for how open the mouth is, given the shape weights. */
export function opennessOf(weights: ArrayLike<number>): number {
  let sum = 0;
  for (let i = 0; i < VISEME_COUNT; i += 1) sum += weights[i] * OPENNESS[VISEME_IDS[i]];
  return sum;
}
