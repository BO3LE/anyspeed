"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { identify, isAbortError } from "@/lib/api/client";
import type { ClipSource, IdentifyResponse } from "@/lib/api/types";
import { micSupport, startRecording, type Recording } from "@/lib/audio/capture";
import { decodeToMono, type PcmAudio } from "@/lib/audio/decode";
import { AudioError } from "@/lib/audio/errors";
import { CLIP_SECONDS, MAX_CLIP_SECONDS, MIN_CLIP_SECONDS, windowStart } from "@/lib/audio/excerpt";
import { prepareClip, TARGET_RATE } from "@/lib/audio/resampleBrowser";
import { wavBlob } from "@/lib/audio/wav";
import { getClientId } from "@/lib/clientId";
import { formatClock } from "@/lib/format";
import { addToLocalHistory } from "@/lib/history";
import { Scoreboard } from "../result/Scoreboard";
import { MicIcon, PauseIcon, PlayIcon, RetryIcon, WarnIcon } from "../ui/Icons";
import { describeError, Spinner } from "../ui/States";
import { FileDrop } from "./FileDrop";
import { emptyLevels, RecorderVisual, type LevelStore } from "./RecorderVisual";
import { WindowPicker } from "./WindowPicker";

const MAX_FILE_BYTES = 80 * 1024 * 1024;
/** Stop even if the audio thread never reports 10 s (stalled input). */
const HARD_STOP_MS = (CLIP_SECONDS + 3) * 1000;

type Phase =
  | { kind: "idle" }
  | { kind: "requesting" }
  | { kind: "recording" }
  | { kind: "picking"; audio: PcmAudio; name: string; startS: number }
  | { kind: "working"; label: string }
  | { kind: "result"; response: IdentifyResponse }
  | { kind: "error"; title: string; message: string; canResend: boolean };

const noopSubscribe = () => () => undefined;

function PrivacyNote({ className = "" }: { className?: string }) {
  return (
    <p className={`text-sm text-ink-soft ${className}`}>
      Your audio is only used to identify the song. It is not stored — only the result is kept.
    </p>
  );
}

export function IdentifyFlow() {
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const support = useSyncExternalStore(noopSubscribe, micSupport, () => "ok" as const);

  const levels = useRef<LevelStore>(emptyLevels());
  const recording = useRef<Recording | null>(null);
  const stopping = useRef(false);
  const hardStop = useRef<ReturnType<typeof setTimeout> | null>(null);
  const abort = useRef<AbortController | null>(null);
  const lastClip = useRef<{ wav: Blob; source: ClipSource } | null>(null);
  const resultRef = useRef<HTMLDivElement | null>(null);

  const fail = useCallback((e: unknown, canResend = false) => {
    if (isAbortError(e)) {
      setPhase({ kind: "idle" });
      return;
    }
    if (e instanceof AudioError) {
      const titles: Record<string, string> = {
        permission_denied: "Microphone access was blocked",
        no_microphone: "No microphone found",
        mic_busy: "The microphone is busy",
        unsupported: "Recording is not supported here",
        insecure_context: "The microphone needs a secure page",
        decode_failed: "That file could not be read",
        too_short: "That clip is too short",
      };
      setPhase({ kind: "error", title: titles[e.code] ?? "Audio problem", message: e.message, canResend: false });
      return;
    }
    const d = describeError(e);
    setPhase({ kind: "error", title: d.title, message: d.message, canResend });
  }, []);

  const send = useCallback(
    async (wav: Blob, source: ClipSource) => {
      setPhase({ kind: "working", label: "Asking both engines…" });
      const controller = new AbortController();
      abort.current = controller;
      try {
        const response = await identify(wav, {
          source,
          clientId: getClientId(),
          debug: true,
          signal: controller.signal,
        });
        addToLocalHistory(response);
        setPhase({ kind: "result", response });
      } catch (e) {
        fail(e, true);
      }
    },
    [fail],
  );

  const submit = useCallback(
    async (audio: PcmAudio, startS: number, lengthS: number, source: ClipSource) => {
      setPhase({ kind: "working", label: "Converting to 8 kHz mono…" });
      try {
        const clip = await prepareClip(audio, startS, lengthS);
        if (clip.durationS < MIN_CLIP_SECONDS) {
          throw new AudioError("too_short", "The engines need at least 1 second of audio. Try again and let it listen a little longer.");
        }
        lastClip.current = { wav: clip.wav, source };
        await send(clip.wav, source);
      } catch (e) {
        fail(e);
      }
    },
    [fail, send],
  );

  const finishRecording = useCallback(async () => {
    const rec = recording.current;
    if (!rec || stopping.current) return;
    stopping.current = true;
    recording.current = null;
    if (hardStop.current) clearTimeout(hardStop.current);
    try {
      const audio = await rec.stop();
      if (audio.samples.length === 0) {
        throw new AudioError("mic_busy", "No audio arrived from the microphone. Check that it is not muted or in use by another app.");
      }
      await submit(audio, 0, CLIP_SECONDS, "mic");
    } catch (e) {
      fail(e);
    } finally {
      stopping.current = false;
    }
  }, [fail, submit]);

  const startMic = useCallback(async () => {
    lastClip.current = null;
    levels.current = emptyLevels();
    setPhase({ kind: "requesting" });
    try {
      const rec = await startRecording((frame) => {
        const store = levels.current;
        store.peaks.push(frame.peak);
        store.times.push(frame.seconds);
        store.rms = frame.rms;
        store.seconds = frame.seconds;
        if (frame.seconds >= CLIP_SECONDS) void finishRecording();
      });
      recording.current = rec;
      hardStop.current = setTimeout(() => void finishRecording(), HARD_STOP_MS);
      setPhase({ kind: "recording" });
    } catch (e) {
      fail(e);
    }
  }, [fail, finishRecording]);

  const onFile = useCallback(
    async (file: File) => {
      lastClip.current = null;
      if (file.size > MAX_FILE_BYTES) {
        setPhase({
          kind: "error",
          title: "That file is too large",
          message: "Files up to 80 MB can be decoded in the browser. Try a shorter or more compressed file.",
          canResend: false,
        });
        return;
      }
      setPhase({ kind: "working", label: "Decoding the file…" });
      try {
        const audio = await decodeToMono(await file.arrayBuffer(), TARGET_RATE);
        const total = audio.samples.length / audio.sampleRate;
        if (total < MIN_CLIP_SECONDS) {
          throw new AudioError("too_short", "That file is shorter than 1 second, which is too little to recognise.");
        }
        // A "30 second" MP3 is often a few frames longer; do not ask for a window over that.
        if (total > MAX_CLIP_SECONDS + 0.5) {
          setPhase({ kind: "picking", audio, name: file.name, startS: windowStart(total, CLIP_SECONDS, 0.5) });
        } else {
          await submit(audio, 0, Math.min(total, MAX_CLIP_SECONDS), "file");
        }
      } catch (e) {
        fail(e);
      }
    },
    [fail, submit],
  );

  const reset = useCallback(() => {
    abort.current?.abort();
    recording.current?.cancel();
    recording.current = null;
    if (hardStop.current) clearTimeout(hardStop.current);
    setPhase({ kind: "idle" });
  }, []);

  // Release the microphone if the visitor leaves mid-recording.
  useEffect(
    () => () => {
      abort.current?.abort();
      recording.current?.cancel();
      if (hardStop.current) clearTimeout(hardStop.current);
    },
    [],
  );

  // Bring the scoreboard into view and move focus to the verdict.
  const resultId = phase.kind === "result" ? phase.response.id : null;
  useEffect(() => {
    if (!resultId || !resultRef.current) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    resultRef.current.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
    document.getElementById("verdict-heading")?.focus({ preventScroll: true });
  }, [resultId]);

  const busy = phase.kind === "requesting" || phase.kind === "recording" || phase.kind === "working";
  const micBlocked = support !== "ok";

  return (
    <div className="container-page grid gap-8">
      {(phase.kind === "idle" || phase.kind === "requesting" || phase.kind === "recording") && (
        <div className="grid gap-6 lg:grid-cols-[1.15fr_1fr]">
          <section aria-label="Listen with the microphone" className="card grid content-center gap-6 bg-lime p-6 md:p-10">
            {phase.kind === "recording" ? (
              <RecorderVisual levels={levels} onStop={() => void finishRecording()} />
            ) : (
              <div className="grid justify-items-center gap-6 text-center">
                <button
                  type="button"
                  onClick={() => void startMic()}
                  disabled={phase.kind === "requesting" || micBlocked}
                  className="group grid size-44 place-items-center rounded-full border border-ink bg-ink text-lime shadow-[0_6px_0_0_#191a23] outline-offset-4 transition-transform hover:-translate-y-1 active:translate-y-1 disabled:opacity-60"
                >
                  {phase.kind === "requesting" ? <Spinner size={56} /> : <MicIcon size={72} />}
                  <span className="sr-only">Start listening for about 10 seconds</span>
                </button>
                <div>
                  <p className="text-2xl font-semibold md:text-3xl">
                    {phase.kind === "requesting" ? "Waiting for microphone permission…" : "Tap to listen"}
                  </p>
                  <p className="mx-auto mt-2 max-w-md text-lg">
                    Play the song near your device. It listens for {CLIP_SECONDS} seconds — you can stop earlier.
                  </p>
                </div>
                {micBlocked && (
                  <p role="alert" className="flex max-w-md items-start gap-2 rounded-xl border border-ink bg-paper px-4 py-3 text-left">
                    <WarnIcon className="mt-0.5" />
                    <span>
                      {support === "insecure_context"
                        ? "Browsers only allow the microphone on HTTPS pages (or localhost). You can still upload a file."
                        : "This browser cannot record audio. You can still upload a file."}
                    </span>
                  </p>
                )}
              </div>
            )}
            <PrivacyNote className="text-center !text-ink" />
          </section>

          <section aria-label="Upload an audio file" className="card bg-mist p-4 md:p-5">
            <FileDrop onFile={(f) => void onFile(f)} disabled={busy} />
          </section>
        </div>
      )}

      {phase.kind === "picking" && (
        <PickWindow
          phase={phase}
          onChange={(startS) => setPhase({ ...phase, startS })}
          onConfirm={() => void submit(phase.audio, phase.startS, CLIP_SECONDS, "file")}
          onCancel={reset}
        />
      )}

      {phase.kind === "working" && (
        <div role="status" className="card flex flex-col items-center gap-5 bg-ink p-10 text-center text-paper md:p-16">
          <Twinkles />
          <p className="flex items-center gap-3 text-2xl font-medium">
            <Spinner size={26} className="text-lime" /> {phase.label}
          </p>
          <button type="button" className="on-dark link text-paper/80" onClick={reset}>
            Cancel
          </button>
        </div>
      )}

      {phase.kind === "error" && (
        <div role="alert" data-testid="identify-error" className="card bg-fail-wash p-6 md:p-10">
          <div className="flex items-start gap-4">
            <span className="grid size-12 flex-none place-items-center rounded-full border border-ink bg-paper">
              <WarnIcon size={24} />
            </span>
            <div>
              <h2 className="text-2xl font-semibold">{phase.title}</h2>
              <p className="mt-2 max-w-2xl text-lg text-ink-soft">{phase.message}</p>
              <div className="mt-5 flex flex-wrap gap-3">
                {phase.canResend && (
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => {
                      const clip = lastClip.current;
                      if (clip) void send(clip.wav, clip.source);
                    }}
                  >
                    <RetryIcon /> Send the same clip again
                  </button>
                )}
                <button type="button" className="btn btn-ghost" onClick={reset}>
                  Start over
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {phase.kind === "result" && (
        <div ref={resultRef} className="grid scroll-mt-24 gap-8">
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" className="btn btn-primary" onClick={() => void startMic()} disabled={micBlocked}>
              <MicIcon size={20} /> Listen again
            </button>
            <FileDrop compact onFile={(f) => void onFile(f)} />
            <Link href="/history" className="link ml-auto">
              Saved to your history
            </Link>
          </div>
          <Scoreboard response={phase.response} headingId="verdict-heading" />
          <PrivacyNote />
        </div>
      )}
    </div>
  );
}

function PickWindow({
  phase,
  onChange,
  onConfirm,
  onCancel,
}: {
  phase: Extract<Phase, { kind: "picking" }>;
  onChange: (startS: number) => void;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const total = phase.audio.samples.length / phase.audio.sampleRate;
  const audioEl = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);

  const stopPreview = useCallback(() => {
    const el = audioEl.current;
    if (el) {
      el.pause();
      URL.revokeObjectURL(el.src);
      audioEl.current = null;
    }
    setPlaying(false);
  }, []);

  useEffect(() => stopPreview, [stopPreview]);

  const togglePreview = () => {
    if (playing) {
      stopPreview();
      return;
    }
    const { samples, sampleRate } = phase.audio;
    const from = Math.floor(phase.startS * sampleRate);
    const slice = samples.subarray(from, from + Math.floor(CLIP_SECONDS * sampleRate));
    const el = new Audio(URL.createObjectURL(wavBlob(slice, sampleRate)));
    el.onended = stopPreview;
    audioEl.current = el;
    setPlaying(true);
    void el.play().catch(stopPreview);
  };

  return (
    <section aria-label="Choose which part of the file to identify" className="card grid gap-6 p-6 md:p-10">
      <div>
        <p className="eyebrow text-ink-soft">Long file · {formatClock(total)}</p>
        <h2 className="mt-1 break-words text-2xl font-semibold md:text-3xl">{phase.name}</h2>
        <p className="mt-2 max-w-2xl text-lg text-ink-soft">
          The engines listen to {CLIP_SECONDS} seconds. The middle of the file is selected — drag the highlighted
          window, or use the slider, to pick another part.
        </p>
      </div>
      <WindowPicker
        audio={phase.audio}
        windowS={CLIP_SECONDS}
        startS={phase.startS}
        onChange={(s) => {
          stopPreview();
          onChange(s);
        }}
      />
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="btn btn-primary" onClick={() => { stopPreview(); onConfirm(); }}>
          Identify this part
        </button>
        <button type="button" className="btn btn-ghost" onClick={togglePreview} aria-pressed={playing}>
          {playing ? <PauseIcon size={18} /> : <PlayIcon size={18} />} {playing ? "Stop preview" : "Play selection"}
        </button>
        <button
          type="button"
          className="btn btn-ghost"
          onClick={() => {
            stopPreview();
            onChange(windowStart(total, CLIP_SECONDS, 0.5));
          }}
        >
          Back to the middle
        </button>
        <button type="button" className="link ml-auto" onClick={() => { stopPreview(); onCancel(); }}>
          Cancel
        </button>
      </div>
    </section>
  );
}

/** A small constellation that twinkles while the engines work. */
function Twinkles() {
  const stars = [
    [20, 40, 3], [52, 14, 2], [88, 52, 4], [120, 22, 2.5], [150, 60, 3], [186, 30, 4], [214, 58, 2], [240, 18, 3],
  ];
  return (
    <svg viewBox="0 0 260 76" className="h-20 w-64" aria-hidden>
      <polyline
        points={stars.map(([x, y]) => `${x},${y}`).join(" ")}
        fill="none"
        stroke="#FFFFFF"
        strokeOpacity="0.25"
        strokeDasharray="3 4"
      />
      {stars.map(([x, y, r], i) => (
        <circle
          key={i}
          cx={x}
          cy={y}
          r={r}
          fill={i % 3 === 0 ? "#B9FF66" : "#FFFFFF"}
          className="animate-twinkle"
          style={{ animationDelay: `${i * 0.22}s` }}
        />
      ))}
    </svg>
  );
}
