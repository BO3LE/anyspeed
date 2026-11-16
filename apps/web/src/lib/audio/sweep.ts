import type { PcmAudio } from "./decode";
import { CLIP_SECONDS, windowStart } from "./excerpt";
import { timeStretch, type StretchOptions } from "./stretch";

/**
 * Render a `lengthS` excerpt of `audio` played at `speed`, taken from the
 * middle of the song. Only the part of the song that is needed gets stretched,
 * which keeps a 15-speed sweep quick.
 */
export async function renderStretchedExcerpt(
  audio: PcmAudio,
  speed: number,
  lengthS: number = CLIP_SECONDS,
  options: StretchOptions = {},
): Promise<PcmAudio> {
  const sr = audio.sampleRate;
  const totalS = audio.samples.length / sr;
  const marginS = 0.6; // extra output on each side, trimmed after stretching
  const neededS = Math.min(totalS, (lengthS + 2 * marginS) * speed);
  const inStart = Math.max(0, (totalS - neededS) / 2);
  const slice = audio.samples.subarray(Math.floor(inStart * sr), Math.floor((inStart + neededS) * sr));

  const { samples } = await timeStretch(slice, sr, speed, options);
  const outTotal = samples.length / sr;
  const from = Math.floor(windowStart(outTotal, lengthS, 0.5) * sr);
  const to = Math.min(samples.length, from + Math.floor(lengthS * sr));
  return { samples: samples.subarray(from, to), sampleRate: sr };
}
