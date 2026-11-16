import { audioContextCtor, tryOfflineContext } from "./context";
import { AudioError } from "./errors";
import { mixToMono } from "./resample";

export interface PcmAudio {
  samples: Float32Array;
  sampleRate: number;
}

function decodeWith(ctx: BaseAudioContext, data: ArrayBuffer): Promise<AudioBuffer> {
  // Promise + callback form: old Safari only supports the callbacks.
  return new Promise<AudioBuffer>((resolve, reject) => {
    const maybe = ctx.decodeAudioData(data, resolve, reject);
    if (maybe && typeof maybe.catch === "function") maybe.catch(reject);
  });
}

/**
 * Decode any audio file the browser understands into mono float PCM.
 *
 * The browser resamples to the decoding context's rate, so asking for 8000 Hz
 * gives the API's preferred rate in one step where that is supported. If the
 * browser refuses that rate we decode at 44100 Hz and the caller resamples.
 */
export async function decodeToMono(data: ArrayBuffer, preferredRate = 44100): Promise<PcmAudio> {
  const copy = data.slice(0); // decodeAudioData detaches its input
  let ctx: BaseAudioContext | null =
    tryOfflineContext(1, 1, preferredRate) ?? tryOfflineContext(1, 1, 44100);
  let toClose: AudioContext | null = null;
  if (!ctx) {
    const Ctor = audioContextCtor();
    if (!Ctor) throw new AudioError("unsupported", "This browser has no Web Audio support.");
    toClose = new Ctor();
    ctx = toClose;
  }
  try {
    const buffer = await decodeWith(ctx, copy);
    if (buffer.length === 0) throw new Error("empty");
    const channels: Float32Array[] = [];
    for (let c = 0; c < buffer.numberOfChannels; c++) channels.push(buffer.getChannelData(c));
    const mono = mixToMono(channels);
    // Copy so the samples do not keep the AudioBuffer alive.
    return { samples: channels.length === 1 ? mono.slice() : mono, sampleRate: buffer.sampleRate };
  } catch (e) {
    if (e instanceof AudioError) throw e;
    throw new AudioError(
      "decode_failed",
      "This file could not be decoded as audio. Try an MP3, WAV, M4A, OGG or FLAC file.",
    );
  } finally {
    if (toClose) void toClose.close().catch(() => undefined);
  }
}

export async function fetchAndDecode(
  url: string,
  preferredRate = 44100,
  signal?: AbortSignal,
): Promise<PcmAudio> {
  let res: Response;
  try {
    res = await fetch(url, { signal });
  } catch (e) {
    if ((e as { name?: string })?.name === "AbortError") throw e;
    throw new AudioError("fetch_failed", "The preview audio could not be downloaded.");
  }
  if (!res.ok) {
    throw new AudioError("fetch_failed", `The preview audio could not be downloaded (status ${res.status}).`);
  }
  return decodeToMono(await res.arrayBuffer(), preferredRate);
}
