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
