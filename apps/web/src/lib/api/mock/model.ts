/**
 * The mock's idea of how each engine behaves under a speed change.
 * These curves are invented for development only — they are never shown
 * without the MOCK DATA badge.
 */

/** Classic: Δt hashes only survive very close to 1×. */
export function classicSurvival(speed: number, sigma = 0.03): number {
  const x = Math.log2(speed) / sigma;
  return Math.exp(-x * x);
}

export function classicHitRate(speed: number, lengthS: number): number {
  const base = 0.99 - 0.35 / lengthS;
  const sigma = 0.024 + 0.0022 * lengthS;
  return clamp01(base * classicSurvival(speed, sigma));
}

export function peaknetHitRate(speed: number, lengthS: number, pitchSt = 0): number {
  const base = 0.985 - 0.36 / lengthS ** 1.15;
  const edge = 0.045 * Math.abs(Math.log2(speed)) ** 1.6;
  const pitchEdge = 0.012 * Math.abs(pitchSt) ** 1.5;
  return clamp01(base - edge - pitchEdge);
}

export function peaknetSpeedMae(speed: number, lengthS: number): number {
  return (0.004 + 0.014 * Math.abs(Math.log2(speed))) * Math.sqrt(10 / lengthS);
}

export function clamp01(v: number): number {
  return Math.min(1, Math.max(0, v));
}

/** Clips shorter than this get no speed estimate (contract: EngineResult.speed is null). */
export const MIN_SPEED_ESTIMATE_S = 5;

/**
 * Classic's top-1 hit rate: with a small database a few chance hash matches
 * are enough to rank first, so it stays well above its found rate.
 */
export function classicTop1Rate(speed: number, lengthS: number): number {
  const found = classicHitRate(speed, lengthS);
  const chance = 0.2 + 0.035 * lengthS;
  return clamp01(found + (1 - found) * chance);
}
