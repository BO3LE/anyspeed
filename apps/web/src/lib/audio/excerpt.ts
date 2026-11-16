/** Choosing which part of a longer recording to send. */

export const CLIP_SECONDS = 10;
/** The API accepts clips up to 30 s; longer uploads need a window. */
export const MAX_CLIP_SECONDS = 30;
export const MIN_CLIP_SECONDS = 1;

/** Start (seconds) of a window of `lengthS` centred at `position` (0..1) of the recording. */
export function windowStart(totalS: number, lengthS: number, position = 0.5): number {
  if (totalS <= lengthS) return 0;
  const start = totalS * position - lengthS / 2;
  return Math.min(totalS - lengthS, Math.max(0, start));
}

/** Min/max envelope with `columns` buckets, for drawing a waveform overview. */
export function waveformEnvelope(samples: Float32Array, columns: number): Float32Array {
  const out = new Float32Array(columns * 2);
  const per = samples.length / columns;
  for (let c = 0; c < columns; c++) {
    const from = Math.floor(c * per);
    const to = Math.min(samples.length, Math.max(from + 1, Math.floor((c + 1) * per)));
    // Sub-sample long buckets: an overview does not need every sample.
    const step = Math.max(1, Math.floor((to - from) / 64));
    let lo = 0;
    let hi = 0;
    for (let i = from; i < to; i += step) {
      const v = samples[i];
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
    out[c * 2] = lo;
    out[c * 2 + 1] = hi;
  }
  return out;
}
