/** Speed helpers shared by the dial, the Speed Lab and the charts. */

/** The 15 time-stretch factors tested in the PeakNetFP paper (Sec. 4). */
export const PAPER_SPEEDS: readonly number[] = [
  0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.975, 1, 1.05, 1.1, 1.2, 1.4, 1.6, 1.8, 2,
];

export const MIN_SPEED = 0.5;
export const MAX_SPEED = 2;

export function clampSpeed(s: number): number {
  return Math.min(MAX_SPEED, Math.max(MIN_SPEED, s));
}

/** Position 0..1 on a log scale where 0.5× → 0, 1× → 0.5, 2× → 1. */
export function speedToUnit(s: number): number {
  return (Math.log2(clampSpeed(s)) + 1) / 2;
}

export function unitToSpeed(u: number): number {
  const c = Math.min(1, Math.max(0, u));
  return 2 ** (c * 2 - 1);
}

export function roundSpeed(s: number, step = 0.01): number {
  return Math.round(clampSpeed(s) / step) * step;
}

/** "1.35×" */
export function formatSpeed(s: number, digits = 2): string {
  const p = 10 ** digits;
  return `${(Math.round(s * p) / p).toFixed(digits)}×`;
}

/** Short form for axis ticks: "0.5×", "0.975×", "1×". */
export function formatSpeedTick(s: number): string {
  return `${Number(s.toFixed(3))}×`;
}

/** Speeds within this band of 1× are described as "original speed". */
export const ORIGINAL_SPEED_TOLERANCE = 0.015;

/** "35% faster", "20% slower", "original speed". */
export function describeSpeed(s: number): string {
  // Work from the same two decimals that formatSpeed shows, so "1.35×" always reads "35% faster".
  const delta = Math.round(s * 100) / 100 - 1;
  if (Math.abs(delta) <= ORIGINAL_SPEED_TOLERANCE) return "original speed";
  const pct = Math.round(Math.abs(delta) * 100);
  return delta > 0 ? `${pct}% faster` : `${pct}% slower`;
}

/** Relative error of an estimated speed against the true one, as a fraction. */
export function speedError(estimated: number, truth: number): number {
  return Math.abs(estimated - truth) / truth;
}

// ---- Pitch (semitones) -----------------------------------------------------------------------

export const MIN_PITCH = -6;
export const MAX_PITCH = 6;
export const PITCH_PRESETS: readonly number[] = [-6, -3, -1, 0, 1, 3, 6];

export function clampPitch(st: number): number {
  return Math.min(MAX_PITCH, Math.max(MIN_PITCH, st));
}

/** Whole semitones: the dial, the presets and the evaluation grid all use them. */
export function roundPitch(st: number): number {
  return clampPitch(Math.round(st)) + 0; // + 0 turns -0 into 0
}

/** Position 0..1 on a linear scale where -6 st → 0, 0 st → 0.5, +6 st → 1. */
export function pitchToUnit(st: number): number {
  return (clampPitch(st) - MIN_PITCH) / (MAX_PITCH - MIN_PITCH);
}

export function unitToPitch(u: number): number {
  const c = Math.min(1, Math.max(0, u));
  return MIN_PITCH + c * (MAX_PITCH - MIN_PITCH);
}

/** "+3 st", "-4 st", "0 st" */
export function formatPitch(st: number): string {
  const r = Math.round(st * 10) / 10 + 0;
  return `${r > 0 ? "+" : ""}${Number.isInteger(r) ? r : r.toFixed(1)} st`;
}

/** Short form for axis ticks: "+3", "-6", "0". */
export function formatPitchTick(st: number): string {
  return `${st > 0 ? "+" : ""}${st}`;
}

/** "original pitch", "3 semitones higher", "1 semitone lower". */
export function describePitch(st: number): string {
  const r = Math.round(st);
  if (r === 0) return "original pitch";
  const n = Math.abs(r);
  return `${n} semitone${n === 1 ? "" : "s"} ${r > 0 ? "higher" : "lower"}`;
}

/** What a record or tape does: speeding up by `speed` raises the pitch by 12·log2(speed) semitones. */
export function resamplePitch(speed: number): number {
  return Math.round(12 * Math.log2(speed)) + 0;
}

/** Inverse of {@link resamplePitch}: the speed that raises the pitch by `st` semitones. */
export function resampleSpeed(st: number): number {
  return 2 ** (st / 12);
}

/** Speeds a linked dial can reach: the pitch dial only goes to ±6 st. */
export const LINKED_MIN_SPEED = resampleSpeed(MIN_PITCH);
export const LINKED_MAX_SPEED = resampleSpeed(MAX_PITCH);

/** True when the pitch is what a resample at this speed would give (the "Nightcore / Slowed + Reverb" diagonal). */
export function isResampled(speed: number, pitchSt: number): boolean {
  return pitchSt === resamplePitch(speed);
}

/** Frequency ratio of a pitch shift. */
export function pitchRatio(st: number): number {
  return 2 ** (st / 12);
}
