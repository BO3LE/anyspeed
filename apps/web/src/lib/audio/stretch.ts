/**
 * Time-stretching for the Speed Lab: change tempo, keep pitch.
 * Everything is rendered offline into a buffer, which is then used both for
 * playback and for the excerpt sent to the API.
 *
 * Primary:  Signalsmith Stretch (MIT) — WASM AudioWorklet rendered through an
 *           OfflineAudioContext, so it runs off the main thread.
 * Fallback: our WSOLA implementation (wsola.ts, the same family as the SoX
 *           `tempo` effect used in the PeakNetFP paper) inside a Web Worker.
 */
import { tryOfflineContext } from "./context";
import { AudioError } from "./errors";
import { resampleSinc } from "./resample";
import { wsolaStretch } from "./wsola";

export type StretchMethod = "none" | "signalsmith" | "wsola-worker" | "wsola-main";

export interface StretchResult {
  samples: Float32Array;
  method: StretchMethod;
}

export interface StretchOptions {
  /** Skip Signalsmith and use WSOLA (used by tests and the `?stretcher=wsola` switch). */
  forceWsola?: boolean;
  /** Pitch shift in semitones, independent of the speed (default 0). */
  pitchSt?: number;
}

/** Signalsmith needs a moment to settle; render this much lead-in and cut it off. */
const PRE_ROLL_S = 0.25;
const SETUP_TIMEOUT_MS = 5000;

function withTimeout<T>(promise: Promise<T>, ms: number, what: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`${what} timed out`)), ms);
    promise.then(
      (v) => {
        clearTimeout(timer);
        resolve(v);
      },
      (e) => {
        clearTimeout(timer);
        reject(e);
      },
    );
  });
}

async function stretchSignalsmith(
  samples: Float32Array,
  sampleRate: number,
  speed: number,
  pitchSt: number,
): Promise<Float32Array> {
  const outLength = Math.round(samples.length / speed);
  const preRoll = Math.round(PRE_ROLL_S * sampleRate);
  const ctx = tryOfflineContext(1, outLength + preRoll, sampleRate);
  if (!ctx || !ctx.audioWorklet) throw new Error("OfflineAudioContext/AudioWorklet unavailable");

  const { default: SignalsmithStretch } = await import("signalsmith-stretch");
  // By default the library builds its AudioWorklet from its own stringified
  // source, which does not survive bundling. Point it at the untouched file
  // instead (emitted as a static asset), which registers the same processor.
  SignalsmithStretch.moduleUrl = new URL(
    "../../../node_modules/signalsmith-stretch/SignalsmithStretch.mjs",
    import.meta.url,
  ).href;
  const setup = (async () => {
    const node = await SignalsmithStretch(ctx, {
      numberOfInputs: 0,
      numberOfOutputs: 1,
      outputChannelCount: [1],
    });
    await node.addBuffers([samples]);
    // Start slightly before the audio (the node zero-pads) so its analysis
    // window is full by the time the first real sample comes out.
    await node.schedule({ active: true, input: -PRE_ROLL_S * speed, rate: speed, semitones: pitchSt, output: 0 });
    node.connect(ctx.destination);
  })();
  await withTimeout(setup, SETUP_TIMEOUT_MS, "Signalsmith Stretch setup");

  const rendered = await ctx.startRendering();
  const out = rendered.getChannelData(0).slice(preRoll, preRoll + outLength);
  // A silent render from non-silent input means the worklet never ran.
  let inPeak = 0;
  for (let i = 0; i < samples.length; i += 97) inPeak = Math.max(inPeak, Math.abs(samples[i]));
  if (inPeak > 1e-4) {
    let outPeak = 0;
    for (let i = 0; i < out.length; i += 97) outPeak = Math.max(outPeak, Math.abs(out[i]));
    if (outPeak < 1e-6) throw new Error("Signalsmith Stretch rendered silence");
  }
  return out;
}

let worker: Worker | null = null;
let nextId = 1;
const pending = new Map<number, { resolve: (s: Float32Array) => void; reject: (e: Error) => void }>();

function getWorker(): Worker {
  if (worker) return worker;
  const w = new Worker(new URL("./wsola.worker.ts", import.meta.url), { type: "module" });
  w.onmessage = (event: MessageEvent<{ id: number; samples?: Float32Array; error?: string }>) => {
    const entry = pending.get(event.data.id);
    if (!entry) return;
    pending.delete(event.data.id);
    if (event.data.samples) entry.resolve(event.data.samples);
    else entry.reject(new Error(event.data.error ?? "WSOLA worker failed"));
  };
  w.onerror = () => {
    for (const entry of pending.values()) entry.reject(new Error("WSOLA worker crashed"));
    pending.clear();
    worker = null;
  };
  worker = w;
  return w;
}

function stretchInWorker(samples: Float32Array, sampleRate: number, speed: number): Promise<Float32Array> {
  return new Promise<Float32Array>((resolve, reject) => {
    const id = nextId++;
    pending.set(id, { resolve, reject });
    const copy = samples.slice();
    getWorker().postMessage({ id, samples: copy, sampleRate, speed }, [copy.buffer]);
  });
}

/**
 * WSOLA only changes the tempo. For a pitch shift, first resample so the audio plays
 * 2^(st/12)× faster (pitch up, tempo up by the same factor), then stretch by speed / 2^(st/12):
 * the net tempo is `speed` and the net pitch is `st` semitones.
 */
function wsolaPlan(samples: Float32Array, sampleRate: number, speed: number, pitchSt: number) {
  if (pitchSt === 0) return { samples, speed };
  const p = 2 ** (pitchSt / 12);
  return { samples: resampleSinc(samples, sampleRate, sampleRate / p), speed: speed / p };
}

/**
 * Stretch mono audio to `speed`× (2 = twice as fast, half as long), and optionally shift its
 * pitch by `pitchSt` semitones. With no pitch shift the pitch is unchanged.
 */
export async function timeStretch(
  samples: Float32Array,
  sampleRate: number,
  speed: number,
  options: StretchOptions = {},
): Promise<StretchResult> {
  if (!(speed > 0)) throw new AudioError("stretch_failed", "Speed must be positive.");
  const pitchSt = options.pitchSt ?? 0;
  if (!Number.isFinite(pitchSt)) throw new AudioError("stretch_failed", "Pitch shift must be a number.");
  if (Math.abs(speed - 1) < 1e-6 && pitchSt === 0) return { samples, method: "none" };

  if (!options.forceWsola) {
    try {
      return { samples: await stretchSignalsmith(samples, sampleRate, speed, pitchSt), method: "signalsmith" };
    } catch (e) {
      console.warn("[AnySpeed] Signalsmith Stretch unavailable, falling back to WSOLA:", e);
    }
  }
  const plan = wsolaPlan(samples, sampleRate, speed, pitchSt);
  try {
    return { samples: await stretchInWorker(plan.samples, sampleRate, plan.speed), method: "wsola-worker" };
  } catch {
    try {
      return { samples: wsolaStretch(plan.samples, sampleRate, plan.speed), method: "wsola-main" };
    } catch {
      throw new AudioError("stretch_failed", "The audio could not be time-stretched in this browser.");
    }
  }
}

export const STRETCH_METHOD_LABEL: Record<StretchMethod, string> = {
  none: "original audio (1×, no processing)",
  signalsmith: "Signalsmith Stretch",
  "wsola-worker": "WSOLA (built-in fallback)",
  "wsola-main": "WSOLA (built-in fallback)",
};
