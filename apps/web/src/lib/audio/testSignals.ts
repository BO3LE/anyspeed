/** Helpers shared by the DSP unit tests. */

export function sine(hz: number, sampleRate: number, seconds: number, amp = 1): Float32Array {
  const out = new Float32Array(Math.round(sampleRate * seconds));
  for (let i = 0; i < out.length; i++) out[i] = amp * Math.sin((2 * Math.PI * hz * i) / sampleRate);
  return out;
}

export function rms(x: Float32Array, from = 0, to = x.length): number {
  let s = 0;
  for (let i = from; i < to; i++) s += x[i] * x[i];
  return Math.sqrt(s / Math.max(1, to - from));
}

/** Magnitude of one frequency (Goertzel-style correlation), normalised so a unit sine gives 1. */
export function toneLevel(x: Float32Array, hz: number, sampleRate: number, from = 0, to = x.length): number {
  let re = 0;
  let im = 0;
  const w = (2 * Math.PI * hz) / sampleRate;
  for (let i = from; i < to; i++) {
    re += x[i] * Math.cos(w * i);
    im += x[i] * Math.sin(w * i);
  }
  return (2 * Math.hypot(re, im)) / Math.max(1, to - from);
}

/** Frequency with the most energy in [lo, hi], scanned in `step` Hz. */
export function dominantHz(
  x: Float32Array,
  sampleRate: number,
  lo: number,
  hi: number,
  step = 1,
): number {
  const from = Math.floor(x.length * 0.2);
  const to = Math.floor(x.length * 0.8);
  let best = lo;
  let bestLevel = -1;
  for (let f = lo; f <= hi; f += step) {
    const level = toneLevel(x, f, sampleRate, from, to);
    if (level > bestLevel) {
      bestLevel = level;
      best = f;
    }
  }
  return best;
}

/** A tone with a short click every `period` seconds — lets tests measure tempo. */
export function clickTrack(sampleRate: number, seconds: number, period: number): Float32Array {
  const out = sine(440, sampleRate, seconds, 0.3);
  for (let t = period; t < seconds; t += period) {
    const s = Math.floor(t * sampleRate);
    for (let i = 0; i < sampleRate * 0.01 && s + i < out.length; i++) {
      out[s + i] +=
        0.6 * Math.sin((2 * Math.PI * 1500 * i) / sampleRate) * Math.exp(-i / (sampleRate * 0.003));
    }
  }
  return out;
}

/** Median spacing (seconds) between the 1.5 kHz clicks of a clickTrack. */
export function medianClickGap(x: Float32Array, sampleRate: number): number {
  const hopS = 0.004;
  const hop = Math.floor(sampleRate * hopS);
  const env: number[] = [];
  for (let s = 0; s + hop < x.length; s += hop) env.push(toneLevel(x, 1500, sampleRate, s, s + hop));
  const max = Math.max(...env);
  const peaks: number[] = [];
  for (let i = 1; i < env.length - 1; i++) {
    if (env[i] > 0.4 * max && env[i] >= env[i - 1] && env[i] > env[i + 1]) {
      if (peaks.length === 0 || i - peaks[peaks.length - 1] > 10) peaks.push(i);
    }
  }
  const gaps = peaks.slice(1).map((p, i) => (p - peaks[i]) * hopS).sort((a, b) => a - b);
  return gaps[gaps.length >> 1];
}
