/**
 * Pure-JS sample-rate conversion: windowed-sinc low-pass + resample.
 *
 * This is the fallback for browsers that refuse to create an 8000 Hz
 * OfflineAudioContext (see resampleBrowser.ts). It has no DOM dependency so
 * it is unit-tested in Node (resample.test.ts).
 */

/** Zeroth-order modified Bessel function of the first kind (for the Kaiser window). */
function besselI0(x: number): number {
  let sum = 1;
  let term = 1;
  const half = x / 2;
  for (let k = 1; k < 40; k++) {
    term *= (half / k) * (half / k);
    sum += term;
    if (term < 1e-12 * sum) break;
  }
  return sum;
}

const TABLE_RESOLUTION = 512; // table entries per zero crossing
const tableCache = new Map<string, Float32Array>();

/** Half of a Kaiser-windowed sinc, sampled TABLE_RESOLUTION times per zero crossing. */
function sincTable(zeroCrossings: number, beta: number): Float32Array {
  const key = `${zeroCrossings}:${beta}`;
  const cached = tableCache.get(key);
  if (cached) return cached;
  const size = zeroCrossings * TABLE_RESOLUTION + 2;
  const table = new Float32Array(size);
  const i0Beta = besselI0(beta);
  for (let i = 0; i < size; i++) {
    const u = i / TABLE_RESOLUTION; // distance in zero crossings
    if (u >= zeroCrossings) {
      table[i] = 0;
      continue;
    }
    const sinc = u === 0 ? 1 : Math.sin(Math.PI * u) / (Math.PI * u);
    const r = u / zeroCrossings;
    const window = besselI0(beta * Math.sqrt(1 - r * r)) / i0Beta;
    table[i] = sinc * window;
  }
  tableCache.set(key, table);
  return table;
}

export interface ResampleOptions {
  /** Filter half-width in zero crossings. More = sharper cut-off, slower. */
  zeroCrossings?: number;
  /** Kaiser beta. 8 ≈ −80 dB stop-band. */
  beta?: number;
  /** Pass-band edge as a fraction of the lower Nyquist frequency. */
  rolloff?: number;
}

/**
 * Resample mono audio from `fromRate` to `toRate`.
 * When downsampling the kernel is widened so it also acts as the
 * anti-aliasing low-pass ("low-pass + decimate" in one pass); it handles
 * non-integer ratios such as 44100 → 8000.
 */
export function resampleSinc(
  input: Float32Array,
  fromRate: number,
  toRate: number,
  options: ResampleOptions = {},
): Float32Array {
  if (!(fromRate > 0) || !(toRate > 0)) {
    throw new RangeError("Sample rates must be positive.");
  }
  if (fromRate === toRate) return input.slice();
  const zeroCrossings = options.zeroCrossings ?? 32;
  const beta = options.beta ?? 8;
  const rolloff = options.rolloff ?? 0.94;

  const ratio = toRate / fromRate;
  // Cut-off relative to the *input* sample rate (1 = input Nyquist).
  const cutoff = Math.min(1, ratio) * rolloff;
  const halfWidth = zeroCrossings / cutoff; // in input samples
  const table = sincTable(zeroCrossings, beta);
  const scale = cutoff * TABLE_RESOLUTION;

  const n = input.length;
  const outLength = Math.round(n * ratio);
  const out = new Float32Array(outLength);
  const step = fromRate / toRate;

  for (let i = 0; i < outLength; i++) {
    const center = i * step;
    let k0 = Math.ceil(center - halfWidth);
    let k1 = Math.floor(center + halfWidth);
    if (k0 < 0) k0 = 0;
    if (k1 > n - 1) k1 = n - 1;
    let acc = 0;
    let wsum = 0;
    for (let k = k0; k <= k1; k++) {
      const pos = Math.abs(center - k) * scale;
      const idx = pos | 0;
      const frac = pos - idx;
      const w = table[idx] + (table[idx + 1] - table[idx]) * frac;
      acc += input[k] * w;
      wsum += w;
    }
    // Normalising by the weight sum keeps unity gain at DC, including at the edges.
    out[i] = wsum !== 0 ? acc / wsum : 0;
  }
  return out;
}

/** Average any number of channels down to one. */
export function mixToMono(channels: Float32Array[]): Float32Array {
  if (channels.length === 0) return new Float32Array(0);
  if (channels.length === 1) return channels[0];
  const n = channels[0].length;
  const out = new Float32Array(n);
  for (const ch of channels) {
    for (let i = 0; i < n; i++) out[i] += ch[i];
  }
  const g = 1 / channels.length;
  for (let i = 0; i < n; i++) out[i] *= g;
  return out;
}

/** Root-mean-square level in dBFS (−Infinity for silence). */
export function rmsDb(samples: Float32Array): number {
  if (samples.length === 0) return -Infinity;
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  const rms = Math.sqrt(sum / samples.length);
  return rms > 0 ? 20 * Math.log10(rms) : -Infinity;
}
