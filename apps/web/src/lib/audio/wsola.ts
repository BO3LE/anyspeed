/**
 * WSOLA time-stretching (tempo change with pitch unchanged), pure JS.
 *
 * Same family as SoX `tempo`, the tool the PeakNetFP paper used to build its
 * time-stretched test set, and it uses SoX's default music parameters:
 * 82 ms segments, 14.68 ms search window, 12 ms overlap.
 *
 * Used as the fallback renderer in the Speed Lab (inside a Web Worker) when
 * the Signalsmith Stretch AudioWorklet cannot render offline. No DOM
 * dependency, so it is unit-tested in Node (wsola.test.ts).
 */

export interface WsolaOptions {
  segmentMs?: number;
  searchMs?: number;
  overlapMs?: number;
}

/**
 * @param input  mono samples
 * @param speed  playback speed: 2 = twice as fast (half as long), 0.5 = half speed
 * @returns stretched mono samples, length ≈ input.length / speed
 */
export function wsolaStretch(
  input: Float32Array,
  sampleRate: number,
  speed: number,
  options: WsolaOptions = {},
): Float32Array {
  if (!(speed > 0)) throw new RangeError("Speed must be positive.");
  const n = input.length;
  const outLength = Math.max(0, Math.round(n / speed));
  if (Math.abs(speed - 1) < 1e-6) return input.slice();

  const segment = Math.max(16, Math.round((sampleRate * (options.segmentMs ?? 82)) / 1000));
  const overlap = Math.max(4, Math.round((sampleRate * (options.overlapMs ?? 12)) / 1000));
  const search = Math.max(2, Math.round((sampleRate * (options.searchMs ?? 14.68)) / 1000));
  const hopOut = segment - overlap;
  const hopIn = hopOut * speed;

  const out = new Float32Array(outLength);
  if (n <= segment || outLength <= segment) {
    // Too short to stretch meaningfully; nearest-segment copy.
    out.set(input.subarray(0, Math.min(n, outLength)));
    return out;
  }

  // Correlate on a decimated grid at high sample rates: the alignment only
  // needs to be good to a fraction of a pitch period.
  const stride = Math.max(1, Math.floor(sampleRate / 16000));

  out.set(input.subarray(0, segment));
  let prevStart = 0;
  let outPos = hopOut;
  const halfSearch = search >> 1;

  for (let k = 1; outPos < outLength; k++) {
    const nominal = Math.round(k * hopIn);
    const tail = prevStart + hopOut; // natural continuation of the previous segment
    if (tail + overlap > n) break;

    let lo = nominal - halfSearch;
    let hi = nominal + halfSearch;
    if (lo < 0) lo = 0;
    if (hi > n - overlap) hi = n - overlap;
    if (lo > hi) break;

    // Best normalised cross-correlation between the previous tail and a candidate start.
    let best = lo;
    let bestScore = -Infinity;
    for (let cand = lo; cand <= hi; cand++) {
      let corr = 0;
      let energy = 1e-9;
      for (let i = 0; i < overlap; i += stride) {
        const c = input[cand + i];
        corr += input[tail + i] * c;
        energy += c * c;
      }
      const score = corr / Math.sqrt(energy);
      if (score > bestScore) {
        bestScore = score;
        best = cand;
      }
    }

    // Linear cross-fade over the overlap, then copy the rest of the segment.
    const fadeEnd = Math.min(overlap, outLength - outPos);
    for (let i = 0; i < fadeEnd; i++) {
      const g = i / overlap;
      out[outPos + i] = input[tail + i] * (1 - g) + input[best + i] * g;
    }
    const copyFrom = best + overlap;
    const copyTo = outPos + overlap;
    const count = Math.min(segment - overlap, n - copyFrom, outLength - copyTo);
    if (count > 0) {
      out.set(input.subarray(copyFrom, copyFrom + count), copyTo);
    }
    if (count < segment - overlap) break; // ran out of input or output

    prevStart = best;
    outPos += hopOut;
  }
  return out;
}
