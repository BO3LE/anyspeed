import { tryOfflineContext } from "./context";
import type { PcmAudio } from "./decode";
import { resampleSinc, rmsDb } from "./resample";
import { wavBlob } from "./wav";

/** The API's preferred upload format: mono, 16-bit PCM, 8000 Hz. */
export const TARGET_RATE = 8000;

export type ResampleMethod = "none" | "offline-context" | "js-sinc";

/**
 * Resample mono PCM. Uses the browser's own resampler through an
 * OfflineAudioContext at the target rate; if the browser refuses to create one
 * (older Safari will not go down to 8000 Hz) it falls back to the tested
 * windowed-sinc implementation in resample.ts.
 */
export async function resampleTo(
  samples: Float32Array,
  fromRate: number,
  toRate: number = TARGET_RATE,
  forceJs = false,
): Promise<{ samples: Float32Array; method: ResampleMethod }> {
  if (fromRate === toRate) return { samples, method: "none" };
  const outLength = Math.round((samples.length * toRate) / fromRate);

  if (!forceJs && samples.length > 0) {
    const ctx = tryOfflineContext(1, outLength, toRate);
    if (ctx) {
      try {
        const buffer = ctx.createBuffer(1, samples.length, fromRate);
        buffer.getChannelData(0).set(samples);
        const source = ctx.createBufferSource();
        source.buffer = buffer;
        source.connect(ctx.destination);
        source.start(0);
        const rendered = await ctx.startRendering();
        if (rendered.sampleRate === toRate && rendered.length > 0) {
          return { samples: rendered.getChannelData(0).slice(), method: "offline-context" };
        }
      } catch {
        /* fall through to the JS resampler */
      }
    }
  }
  return { samples: resampleSinc(samples, fromRate, toRate), method: "js-sinc" };
}

export interface PreparedClip {
  wav: Blob;
  durationS: number;
  rmsDb: number;
  resampleMethod: ResampleMethod;
}

/**
 * Cut [startS, startS + lengthS] out of a mono recording and turn it into the
 * upload format: 8000 Hz, 16-bit PCM WAV.
 */
export async function prepareClip(
  audio: PcmAudio,
  startS = 0,
  lengthS = Infinity,
): Promise<PreparedClip> {
  const from = Math.max(0, Math.floor(startS * audio.sampleRate));
  const to = Math.min(audio.samples.length, Math.floor((startS + lengthS) * audio.sampleRate));
  const slice = audio.samples.subarray(from, Math.max(from, to));
  const { samples, method } = await resampleTo(slice, audio.sampleRate, TARGET_RATE);
  return {
    wav: wavBlob(samples, TARGET_RATE),
    durationS: samples.length / TARGET_RATE,
    rmsDb: rmsDb(samples),
    resampleMethod: method,
  };
}
