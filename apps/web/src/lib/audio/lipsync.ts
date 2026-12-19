/**
 * Lip-sync for the Speed Lab's singer, without Web Audio.
 *
 * The Speed Lab plays a stretched song as a WAV in a plain <audio> element. This module reads the same
 * samples and turns their loudness into the two tracks the Stage logic plays (lib/stage): mouth shapes
 * and expression. The singer then follows `audio.currentTime`; nothing is connected to the sound, so
 * no AudioContext can leave it silent.
 *
 * A song is a full mix, not a voice, so there are no words to read from it. The mouth opens with the
 * movement of the loudness (louder than the last half second: wider), and closes in quiet passages.
 * For a real vocal, use the viseme analyser in packages/visemes instead.
 */
import type { ExpressionTrack, VisemeTrack } from "@/lib/stage/contract";
import { decodeWavPcm16 } from "./wav";

/** Length of one loudness frame, seconds. */
export const HOP_S = 0.01;
/** One mouth cue is written per this many frames. */
const CUE_EVERY = 4;
/** The "last half second" the loudness is compared with: frames either side. */
const SLOW_HALF = 30;
/** Shortest time between two note starts, seconds. */
const ONSET_GAP_S = 0.2;

export interface LoudnessTracks {
  visemes: VisemeTrack;
  expression: ExpressionTrack;
}

/** Root-mean-square level of each frame of `hop` seconds. */
export function rmsEnvelope(samples: Float32Array, sampleRate: number, hop: number = HOP_S): Float32Array {
  const size = Math.max(1, Math.round(sampleRate * hop));
  const frames = Math.floor(samples.length / size);
  const out = new Float32Array(frames);
  for (let f = 0; f < frames; f += 1) {
    let sum = 0;
    for (let i = f * size, end = i + size; i < end; i += 1) sum += samples[i] * samples[i];
    out[f] = Math.sqrt(sum / size);
  }
  return out;
}

/** Mean of `values` over `half` frames either side of each frame. */
function movingMean(values: Float32Array, half: number): Float32Array {
  const n = values.length;
  const prefix = new Float64Array(n + 1);
  for (let i = 0; i < n; i += 1) prefix[i + 1] = prefix[i] + values[i];
  const out = new Float32Array(n);
  for (let i = 0; i < n; i += 1) {
    const from = Math.max(0, i - half);
    const to = Math.min(n, i + half + 1);
    out[i] = (prefix[to] - prefix[from]) / (to - from);
  }
  return out;
}

const clamp01 = (x: number) => (x <= 0 ? 0 : x >= 1 ? 1 : x);
const round3 = (x: number) => Math.round(x * 1000) / 1000;

/** Mouth and expression tracks from mono samples. The result does not depend on how loud the file is. */
export function loudnessTracks(samples: Float32Array, sampleRate: number): LoudnessTracks {
  const duration = samples.length / sampleRate;
  const fast = movingMean(rmsEnvelope(samples, sampleRate), 2);
  const slow = movingMean(fast, SLOW_HALF);
  const n = fast.length;

  // The level of the loud parts: the 95th percentile of the frames.
  const sorted = Float32Array.from(fast).sort();
  const reference = n > 0 ? sorted[Math.min(n - 1, Math.floor(n * 0.95))] : 0;
  const silent = reference < 1e-4;

  // How open the mouth is in each frame, 0..1.
  const open = new Float32Array(n);
  const swell = new Float32Array(n);
  if (!silent) {
    for (let i = 0; i < n; i += 1) {
      const gate = clamp01((slow[i] / reference - 0.05) / 0.15);
      const audible = clamp01((fast[i] / reference - 0.04) / 0.1);
      swell[i] = (fast[i] - slow[i]) / (slow[i] + reference * 0.02);
      open[i] = clamp01(0.45 + 1.4 * swell[i]) * gate * audible;
    }
  }

  const cues: VisemeTrack["cues"] = [{ t: 0, v: "sil", w: 0 }];
  let lastWeight = 0;
  for (let i = 0; i < n; i += CUE_EVERY) {
    let weight = 0;
    for (let j = i; j < Math.min(n, i + CUE_EVERY); j += 1) weight = Math.max(weight, open[j]);
    weight = weight < 0.05 ? 0 : round3(weight);
    if (Math.abs(weight - lastWeight) < 0.04 && (weight === 0) === (lastWeight === 0)) continue;
    const t = round3(i * HOP_S);
    if (t === 0) cues.length = 0;
    cues.push(weight === 0 ? { t, v: "sil", w: 0 } : { t, v: "aa", w: weight });
    lastWeight = weight;
  }

  // Expression: loudness against the loud parts, in 20 ms steps; a song has no single melody to follow.
  const energy: number[] = [];
  for (let i = 0; i + 1 < n; i += 2) energy.push(silent ? 0 : round3(clamp01((fast[i] + fast[i + 1]) / (2 * reference))));
  const onsets: number[] = [];
  for (let i = 1; i < n; i += 1) {
    if (silent || swell[i] < 0.35 || swell[i - 1] >= 0.35 || open[i] === 0) continue;
    const t = round3(i * HOP_S);
    if (onsets.length === 0 || t - onsets[onsets.length - 1] >= ONSET_GAP_S) onsets.push(t);
  }

  return {
    visemes: { schema: "anyspeed.visemes/1", duration_s: round3(duration), cues },
    expression: { schema: "anyspeed.expression/1", hop_s: HOP_S * 2, energy, pitch: energy.map(() => null), onsets_s: onsets },
  };
}

/** Tracks for a 16-bit PCM WAV file, or null if it is not one. */
export function tracksFromWav(buffer: ArrayBuffer): LoudnessTracks | null {
  const decoded = decodeWavPcm16(buffer);
  return decoded && decoded.samples.length > 0 ? loudnessTracks(decoded.samples, decoded.sampleRate) : null;
}

/**
 * Tracks for the WAV an <audio> element is playing, given its address (the Speed Lab's is a `blob:` one,
 * so this reads memory, not the network). Null when it cannot be read as a WAV.
 */
export async function tracksFromUrl(url: string, signal?: AbortSignal): Promise<LoudnessTracks | null> {
  try {
    const response = await fetch(url, { signal });
    if (!response.ok) return null;
    return tracksFromWav(await response.arrayBuffer());
  } catch {
    return null;
  }
}
