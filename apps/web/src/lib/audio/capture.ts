/**
 * Microphone capture as raw PCM.
 *
 * - getUserMedia with echo cancellation, noise suppression and auto gain
 *   switched OFF: those are built for speech and wreck music fingerprints.
 * - Samples are taken straight from the audio graph with an AudioWorklet
 *   (public/worklets/pcm-capture.js); a ScriptProcessorNode is the fallback
 *   for browsers without AudioWorklet. No MediaRecorder, so no codec.
 */
import { audioContextCtor } from "./context";
import type { PcmAudio } from "./decode";
import { AudioError } from "./errors";

export interface LevelFrame {
  /** RMS of the latest chunk, 0..1. */
  rms: number;
  /** Peak of the latest chunk, 0..1. */
  peak: number;
  /** Seconds captured so far. */
  seconds: number;
}

export interface Recording {
  readonly sampleRate: number;
  readonly method: "audio-worklet" | "script-processor";
  /** Stop and return everything captured. */
  stop(): Promise<PcmAudio>;
  /** Stop and throw the audio away. */
  cancel(): void;
}

export const MIC_CONSTRAINTS: MediaStreamConstraints = {
  audio: {
    echoCancellation: false,
    noiseSuppression: false,
    autoGainControl: false,
    channelCount: 1,
  },
  video: false,
};

export function micSupport(): "ok" | "insecure_context" | "unsupported" {
  if (typeof window === "undefined") return "ok";
  if (!window.isSecureContext) return "insecure_context";
  if (!navigator.mediaDevices?.getUserMedia || !audioContextCtor()) return "unsupported";
  return "ok";
}

function mapGetUserMediaError(e: unknown): AudioError {
  const name = (e as { name?: string })?.name ?? "";
  if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") {
    return new AudioError(
      "permission_denied",
      "Microphone access was blocked. Allow the microphone for this site in your browser settings, then try again.",
    );
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError" || name === "OverconstrainedError") {
    return new AudioError("no_microphone", "No microphone was found on this device.");
  }
  if (name === "NotReadableError" || name === "TrackStartError" || name === "AbortError") {
    return new AudioError(
      "mic_busy",
      "The microphone could not be started. Another app may be using it.",
    );
  }
  return new AudioError("unsupported", "The microphone could not be opened in this browser.");
}

export async function startRecording(onLevel?: (frame: LevelFrame) => void): Promise<Recording> {
  const support = micSupport();
  if (support === "insecure_context") {
    throw new AudioError(
      "insecure_context",
      "Browsers only allow the microphone on HTTPS pages (or localhost).",
    );
  }
  const Ctor = audioContextCtor();
  if (support === "unsupported" || !Ctor) {
    throw new AudioError("unsupported", "This browser cannot record audio. You can upload a file instead.");
  }

  // Create (and start) the AudioContext while we are still inside the tap that
  // called us: Safari will not start one after an awaited permission prompt.
  const ctx = new Ctor();
  if (ctx.state === "suspended") void ctx.resume().catch(() => undefined);

  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia(MIC_CONSTRAINTS);
  } catch (e) {
    void ctx.close().catch(() => undefined);
    throw mapGetUserMediaError(e);
  }
  if (ctx.state === "suspended") await ctx.resume().catch(() => undefined);
  const source = ctx.createMediaStreamSource(stream);
  // Some browsers only pull audio through nodes that reach the destination,
  // so route through a muted gain.
  const mute = ctx.createGain();
  mute.gain.value = 0;
  mute.connect(ctx.destination);

  const chunks: Float32Array[] = [];
  let frames = 0;
  let closed = false;

  const push = (chunk: Float32Array) => {
    if (closed) return;
    chunks.push(chunk);
    frames += chunk.length;
    if (onLevel) {
      let sum = 0;
      let peak = 0;
      for (let i = 0; i < chunk.length; i++) {
        const v = Math.abs(chunk[i]);
        sum += v * v;
        if (v > peak) peak = v;
      }
      onLevel({ rms: Math.sqrt(sum / chunk.length), peak, seconds: frames / ctx.sampleRate });
    }
  };

  let method: Recording["method"];
  let flush: () => Promise<void> = async () => undefined;
  let node: AudioNode;

  try {
    if (!ctx.audioWorklet || typeof AudioWorkletNode === "undefined") throw new Error("no worklet");
    await ctx.audioWorklet.addModule("/worklets/pcm-capture.js");
    const worklet = new AudioWorkletNode(ctx, "pcm-capture", {
      numberOfInputs: 1,
      numberOfOutputs: 1,
      channelCount: 1,
      channelCountMode: "explicit",
    });
    let onFlushed: (() => void) | null = null;
    worklet.port.onmessage = (event: MessageEvent) => {
      const data = event.data as { type: string; samples?: Float32Array };
      if (data.type === "chunk" && data.samples) push(data.samples);
      else if (data.type === "flushed") onFlushed?.();
    };
    flush = () =>
      new Promise<void>((resolve) => {
        const timer = setTimeout(resolve, 300);
        onFlushed = () => {
          clearTimeout(timer);
          resolve();
        };
        worklet.port.postMessage("flush");
      });
    node = worklet;
    method = "audio-worklet";
  } catch {
    // Deprecated but universally available fallback.
    const processor = ctx.createScriptProcessor(4096, 1, 1);
    processor.onaudioprocess = (event) => {
      push(new Float32Array(event.inputBuffer.getChannelData(0)));
    };
    node = processor;
    method = "script-processor";
  }

  source.connect(node);
  node.connect(mute);

  const teardown = () => {
    closed = true;
    try {
      source.disconnect();
      node.disconnect();
      mute.disconnect();
    } catch {
      /* already disconnected */
    }
    stream.getTracks().forEach((t) => t.stop());
    void ctx.close().catch(() => undefined);
  };

  return {
    sampleRate: ctx.sampleRate,
    method,
    async stop() {
      await flush();
      const total = frames;
      const samples = new Float32Array(total);
      let offset = 0;
      for (const c of chunks) {
        samples.set(c, offset);
        offset += c.length;
      }
      const sampleRate = ctx.sampleRate;
      teardown();
      return { samples, sampleRate };
    },
    cancel() {
      teardown();
    },
  };
}
