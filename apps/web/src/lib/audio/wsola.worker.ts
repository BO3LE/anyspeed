/// <reference lib="webworker" />
/** Web Worker wrapper around the WSOLA stretcher (fallback renderer). */
import { wsolaStretch } from "./wsola";

interface StretchRequest {
  id: number;
  samples: Float32Array;
  sampleRate: number;
  speed: number;
}

self.onmessage = (event: MessageEvent<StretchRequest>) => {
  const { id, samples, sampleRate, speed } = event.data;
  try {
    const out = wsolaStretch(samples, sampleRate, speed);
    (self as DedicatedWorkerGlobalScope).postMessage({ id, samples: out }, [out.buffer]);
  } catch (e) {
    (self as DedicatedWorkerGlobalScope).postMessage({ id, error: String(e) });
  }
};
