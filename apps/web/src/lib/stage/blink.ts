/**
 * Blinking as a function of time: no state, so it is the same at any frame rate and can be tested.
 *
 * Blink k happens near k * period, moved by a repeatable pseudo-random amount, which keeps every gap
 * between two blinks inside the persona's range.
 */

const CLOSE_S = 0.07;
const HOLD_S = 0.03;
const OPEN_S = 0.13;
export const BLINK_S = CLOSE_S + HOLD_S + OPEN_S;

/** A repeatable number in 0..1 for a whole number and a seed. */
export function hash01(k: number, seed: number): number {
  let h = (Math.imul(k | 0, 0x9e3779b1) ^ Math.imul((seed | 0) + 0x7f4a7c15, 0x85ebca6b)) >>> 0;
  h ^= h >>> 15;
  h = Math.imul(h, 0x2c1b3c6d) >>> 0;
  h ^= h >>> 12;
  h = Math.imul(h, 0x297a2d39) >>> 0;
  h ^= h >>> 15;
  return (h >>> 0) / 4294967296;
}

/** The start time of blink `k` for gaps between `min` and `max` seconds. */
export function blinkStart(k: number, seed: number, min: number, max: number): number {
  const period = (min + max) / 2;
  return k * period + (hash01(k, seed) - 0.5) * ((max - min) / 2);
}

function envelope(x: number): number {
  if (x <= 0 || x >= BLINK_S) return 0;
  if (x < CLOSE_S) {
    const t = x / CLOSE_S;
    return t * t * (3 - 2 * t);
  }
  if (x < CLOSE_S + HOLD_S) return 1;
  const t = 1 - (x - CLOSE_S - HOLD_S) / OPEN_S;
  return t * t * (3 - 2 * t);
}

/** How closed the eyes are (0 open, 1 shut) at time `t` seconds. `every` is the range of gaps between blinks. */
export function blinkAt(t: number, seed: number, every: readonly [number, number]): number {
  const [min, max] = every;
  const period = (min + max) / 2;
  if (!(period > 0) || t < 0) return 0;
  const k = Math.round(t / period);
  let w = 0;
  for (let j = k - 1; j <= k + 1; j += 1) {
    if (j < 1) continue; // nobody blinks the moment the page opens
    w = Math.max(w, envelope(t - blinkStart(j, seed, min, max)));
  }
  return w;
}

/**
 * A lid closes along the curve of the eye, and a shape key moves in a straight line. The models carry a
 * second key per eye holding the difference half-way; given the lid weight it wants this much of it.
 */
export function lidArc(weight: number): number {
  return 4 * weight * (1 - weight);
}
