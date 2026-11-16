/**
 * Procedural "song" generator for mock mode.
 *
 * The mock library has no real recordings, so each mock track gets a short
 * deterministic piece of synthesised music (drums, bass, chords, a lead line).
 * It gives the Speed Lab real audio to stretch without shipping any files.
 * Served by src/app/mock-audio/[id]/route.ts, only when NEXT_PUBLIC_API_MOCK=1.
 */
import { hashString, mulberry32, pick, type Rand } from "./rng";

const SCALES: readonly (readonly number[])[] = [
  [0, 2, 4, 7, 9], // major pentatonic
  [0, 3, 5, 7, 10], // minor pentatonic
  [0, 2, 3, 5, 7, 8, 10], // natural minor
  [0, 2, 4, 5, 7, 9, 11], // major
];

const PROGRESSIONS: readonly (readonly number[])[] = [
  [0, 5, 3, 4],
  [0, 3, 4, 3],
  [0, 4, 5, 3],
  [5, 3, 0, 4],
];

function midiToHz(midi: number): number {
  return 440 * 2 ** ((midi - 69) / 12);
}

function scaleNote(root: number, scale: readonly number[], degree: number): number {
  const len = scale.length;
  const octave = Math.floor(degree / len);
  const idx = ((degree % len) + len) % len;
  return root + scale[idx] + 12 * octave;
}

/** Add a decaying harmonic tone to `out`. */
function addTone(
  out: Float32Array,
  sampleRate: number,
  startS: number,
  durationS: number,
  hz: number,
  gain: number,
  harmonics: readonly number[],
  attackS: number,
  decay: number,
) {
  const start = Math.floor(startS * sampleRate);
  const count = Math.min(out.length - start, Math.floor(durationS * sampleRate));
  if (count <= 0 || start < 0) return;
  const nyquist = sampleRate * 0.45;
  for (let h = 0; h < harmonics.length; h++) {
    const f = hz * (h + 1);
    if (f >= nyquist || harmonics[h] === 0) continue;
    const w = (2 * Math.PI * f) / sampleRate;
    const g = gain * harmonics[h];
    for (let i = 0; i < count; i++) {
      const t = i / sampleRate;
      const env =
        Math.min(1, t / attackS) *
        Math.exp(-decay * t) *
        Math.min(1, (count - i) / (0.01 * sampleRate));
      out[start + i] += g * env * Math.sin(w * i);
    }
  }
}

function addKick(out: Float32Array, sampleRate: number, startS: number, gain: number) {
  const start = Math.floor(startS * sampleRate);
  const count = Math.min(out.length - start, Math.floor(0.22 * sampleRate));
  let phase = 0;
  for (let i = 0; i < count; i++) {
    const t = i / sampleRate;
    const f = 48 + 90 * Math.exp(-t * 28);
    phase += (2 * Math.PI * f) / sampleRate;
    out[start + i] += gain * Math.exp(-t * 14) * Math.sin(phase);
  }
}

function addNoiseHit(
  out: Float32Array,
  sampleRate: number,
  startS: number,
  durationS: number,
  gain: number,
  rand: Rand,
  bright: boolean,
) {
  const start = Math.floor(startS * sampleRate);
  const count = Math.min(out.length - start, Math.floor(durationS * sampleRate));
  let prev = 0;
  for (let i = 0; i < count; i++) {
    const t = i / sampleRate;
    const white = rand() * 2 - 1;
    // One-pole high-pass for hats, band-ish for snares.
    const sample = bright ? white - prev : (white + prev) * 0.5;
    prev = white;
    out[start + i] += gain * Math.exp((-t * 5) / durationS) * sample;
  }
}

export interface SynthOptions {
  durationS?: number;
  sampleRate?: number;
}

/** Deterministically synthesise a mono clip for a mock track id. */
export function synthesizeTrack(
  trackId: string,
  options: SynthOptions = {},
): { samples: Float32Array; sampleRate: number } {
  const durationS = options.durationS ?? 30;
  const sampleRate = options.sampleRate ?? 22050;
  const rand = mulberry32(hashString(`synth:${trackId}`));

  const bpm = 84 + Math.floor(rand() * 56);
  const beat = 60 / bpm;
  const root = 43 + Math.floor(rand() * 12);
  const scale = pick(rand, SCALES);
  const progression = pick(rand, PROGRESSIONS);
  const leadHarmonics = pick(rand, [
    [1, 0.5, 0.25, 0.12],
    [1, 0, 0.33, 0, 0.2],
    [1, 0.7, 0.45, 0.3, 0.2, 0.1],
  ] as const);
  const swing = rand() < 0.4 ? 0.08 : 0;
  const busyHats = rand() < 0.6;

  const out = new Float32Array(Math.floor(durationS * sampleRate));
  const totalBeats = Math.ceil(durationS / beat);
  let leadDegree = 5 + Math.floor(rand() * 4);

  for (let b = 0; b < totalBeats; b++) {
    const t = b * beat;
    const bar = Math.floor(b / 4);
    const beatInBar = b % 4;
    const chordDegree = progression[bar % progression.length];

    // Drums
    if (beatInBar === 0 || beatInBar === 2) addKick(out, sampleRate, t, 0.55);
    if (beatInBar === 1 || beatInBar === 3) {
      addNoiseHit(out, sampleRate, t, 0.16, 0.2, rand, false);
      addTone(out, sampleRate, t, 0.12, 190, 0.12, [1], 0.002, 30);
    }
    addNoiseHit(out, sampleRate, t + beat / 2 + swing * beat, 0.05, 0.1, rand, true);
    if (busyHats) addNoiseHit(out, sampleRate, t + beat / 4, 0.03, 0.05, rand, true);

    // Bass: root on the beat, fifth on some off-beats
    const bassNote = scaleNote(root - 12, scale, chordDegree);
    addTone(out, sampleRate, t, beat * 0.9, midiToHz(bassNote), 0.3, [1, 0.4, 0.15], 0.005, 3.5);

    // Chord stab at the top of each bar
    if (beatInBar === 0) {
      for (const offset of [0, 2, 4]) {
        const note = scaleNote(root + 12, scale, chordDegree + offset);
        addTone(out, sampleRate, t, beat * 3.6, midiToHz(note), 0.07, [1, 0.3, 0.2, 0.1], 0.03, 0.9);
      }
    }

    // Lead: eighth notes on a random walk through the scale
    for (let e = 0; e < 2; e++) {
      if (rand() < 0.22) continue; // rest
      leadDegree += Math.floor(rand() * 5) - 2;
      if (leadDegree < 2) leadDegree += 3;
      if (leadDegree > 14) leadDegree -= 4;
      const note = scaleNote(root + 12, scale, leadDegree);
      const start = t + e * (beat / 2) + (e === 1 ? swing * beat : 0);
      addTone(out, sampleRate, start, beat * 0.48, midiToHz(note), 0.16, leadHarmonics, 0.004, 5);
    }
  }

  // Normalise to a fixed peak and add a short fade-in/out.
  let peak = 1e-6;
  for (let i = 0; i < out.length; i++) peak = Math.max(peak, Math.abs(out[i]));
  const norm = 0.8 / peak;
  const fade = Math.floor(0.02 * sampleRate);
  for (let i = 0; i < out.length; i++) {
    const edge = Math.min(1, i / fade, (out.length - 1 - i) / fade);
    out[i] *= norm * edge;
  }
  return { samples: out, sampleRate };
}
