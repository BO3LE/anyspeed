"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { identify, isAbortError } from "@/lib/api/client";
import { useTrack } from "@/lib/api/hooks";
import type { IdentifyResponse, Track } from "@/lib/api/types";
import { fetchAndDecode, type PcmAudio } from "@/lib/audio/decode";
import { CLIP_SECONDS, windowStart } from "@/lib/audio/excerpt";
import { prepareClip } from "@/lib/audio/resampleBrowser";
import { STRETCH_METHOD_LABEL, timeStretch, type StretchMethod } from "@/lib/audio/stretch";
import { getClientId } from "@/lib/clientId";
import { addToLocalHistory } from "@/lib/history";
import { SINGER_MODEL_URL } from "@/lib/site";
import { describePitch, describeSpeed, formatPitch, formatSpeed } from "@/lib/speeds";
import { useDebounced } from "@/lib/useDebounced";
import { useSpeedPitch } from "@/lib/useSpeedPitch";
import { WindowPicker } from "../identify/WindowPicker";
import { TrackLinks } from "../result/EngineCard";
import { Scoreboard } from "../result/Scoreboard";
import { SectionHeading } from "../ui/PageHeader";
import { ErrorState, LoadingBlock, Spinner } from "../ui/States";
import { BufferPlayer } from "./BufferPlayer";
import { SpeedPitchDial } from "./SpeedPitchDial";
import { SweepPanel } from "./SweepPanel";
import { TrackPicker } from "./TrackPicker";

// three.js + the GLB are heavy and browser-only: load them on demand, never on the server.
const SingingAvatarCard = dynamic(() => import("./SingingAvatarCard").then((m) => m.SingingAvatarCard), {
  ssr: false,
  loading: () => <LoadingBlock label="Loading the singer…" className="card min-h-72" />,
});

interface Rendered {
  key: string;
  samples: Float32Array;
  sampleRate: number;
  speed: number;
  pitchSt: number;
  method: StretchMethod;
}

type Run =
  | { status: "idle" }
  | { status: "working"; key: string }
  | { status: "result"; key: string; response: IdentifyResponse }
  | { status: "error"; key: string; error: unknown };

function Step({ n, title, children }: { n: number; title: string; children?: React.ReactNode }) {
  return (
    <div className="mb-5">
      <h2 className="flex items-center gap-3 text-2xl font-semibold tracking-tight">
        <span className="num grid size-9 flex-none place-items-center rounded-full border border-ink bg-lime text-base">{n}</span>
        {title}
      </h2>
      {children && <p className="mt-2 text-ink-soft">{children}</p>}
    </div>
  );
}

export function SpeedLab() {
  const params = useSearchParams();
  const router = useRouter();
  const paramId = params.get("track");
  const forceWsola = params.get("stretcher") === "wsola";

  const [picked, setPicked] = useState<Track | null>(null);
  const paramTrack = useTrack(picked ? null : paramId);
  const track = picked ?? paramTrack.data ?? null;

  const { speed, pitchSt, linked, setSpeed, setPitch, setLinked } = useSpeedPitch({ speed: 1.35 });
  const renderSpeed = useDebounced(speed, 350);
  const renderPitch = useDebounced(pitchSt, 350);
  const [playing, setPlaying] = useState(false);
  const [audioEl, setAudioEl] = useState<HTMLAudioElement | null>(null);
  // The singer card hands us its "attach the lip-sync analyser" function; the player calls it
  // from inside the play click (an AudioContext may only be started there on Safari).
  const lipsyncTap = useRef<((el: HTMLMediaElement) => void) | null>(null);
  const setLipsyncTap = useCallback((tap: ((el: HTMLMediaElement) => void) | null) => {
    lipsyncTap.current = tap;
  }, []);
  const beforePlay = useCallback((el: HTMLAudioElement) => lipsyncTap.current?.(el), []);

  // --- 1. Load and decode the preview audio --------------------------------
  const [source, setSource] = useState<{ trackId: string; audio: PcmAudio } | null>(null);
  const [sourceError, setSourceError] = useState<{ trackId: string; error: unknown } | null>(null);
  const [reload, setReload] = useState(0);
  const trackId = track?.id ?? null;
  const audioUrl = track?.audio_url ?? null;

  useEffect(() => {
    if (!trackId || !audioUrl) return;
    const controller = new AbortController();
    fetchAndDecode(audioUrl, 44100, controller.signal)
      .then((audio) => {
        setSource({ trackId, audio });
        setSourceError(null);
      })
      .catch((error) => {
        if (!isAbortError(error)) setSourceError({ trackId, error });
      });
    return () => controller.abort();
  }, [trackId, audioUrl, reload]);

  const audio = source && source.trackId === trackId ? source.audio : null;
  const loadError = sourceError && sourceError.trackId === trackId ? sourceError.error : null;

  // --- 2. Render the stretched buffer (used for playback AND for the upload) ---
  const [rendered, setRendered] = useState<Rendered | null>(null);
  const [renderError, setRenderError] = useState<{ key: string; error: unknown } | null>(null);
  const pitchKey = renderPitch ? `${renderPitch > 0 ? "+" : ""}${renderPitch}st` : "";
  const renderKey = audio && trackId ? `${trackId}@${renderSpeed}${pitchKey}${forceWsola ? ":wsola" : ""}` : null;

  useEffect(() => {
    if (!audio || !renderKey) return;
    let live = true;
    timeStretch(audio.samples, audio.sampleRate, renderSpeed, { forceWsola, pitchSt: renderPitch })
      .then((r) => {
        if (live) {
          setRendered({ key: renderKey, samples: r.samples, sampleRate: audio.sampleRate, speed: renderSpeed, pitchSt: renderPitch, method: r.method });
        }
      })
      .catch((error) => {
        if (live) setRenderError({ key: renderKey, error });
      });
    return () => {
      live = false;
    };
  }, [audio, renderKey, renderSpeed, renderPitch, forceWsola]);

  const upToDate = rendered !== null && rendered.key === renderKey && speed === renderSpeed && pitchSt === renderPitch;
  const stretchFailed = renderError !== null && renderError.key === renderKey ? renderError.error : null;
  // Keep the last finished render on screen while a new one is prepared.
  const shown = rendered && trackId && rendered.key.startsWith(`${trackId}@`) ? rendered : null;

  // --- 3. Excerpt + identify -------------------------------------------------
  const [excerptChoice, setExcerptChoice] = useState<{ key: string; startS: number } | null>(null);
  const shownTotal = shown ? shown.samples.length / shown.sampleRate : 0;
  const excerptStart =
    shown && excerptChoice && excerptChoice.key === shown.key
      ? excerptChoice.startS
      : windowStart(shownTotal, CLIP_SECONDS, 0.5);

  const [run, setRun] = useState<Run>({ status: "idle" });
  const abort = useRef<AbortController | null>(null);
  const resultRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => () => abort.current?.abort(), []);

  const runKeyPrefix = trackId ? `${trackId}@` : "";
  const visibleRun: Run = run.status !== "idle" && run.key.startsWith(runKeyPrefix) && trackId ? run : { status: "idle" };

  const identifyExcerpt = useCallback(async () => {
    if (!shown || !track) return;
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    const key = shown.key;
    setRun({ status: "working", key });
    try {
      const clip = await prepareClip({ samples: shown.samples, sampleRate: shown.sampleRate }, excerptStart, CLIP_SECONDS);
      const response = await identify(clip.wav, {
        source: "speedlab",
        trueTrackId: track.id,
        trueSpeed: shown.speed,
        truePitchSt: shown.pitchSt,
        clientId: getClientId(),
        debug: true,
        signal: controller.signal,
      });
      addToLocalHistory(response);
      setRun({ status: "result", key, response });
    } catch (error) {
      if (isAbortError(error)) return;
      setRun({ status: "error", key, error });
    }
  }, [excerptStart, shown, track]);

  const resultId = visibleRun.status === "result" ? visibleRun.response.id : null;
  useEffect(() => {
    if (!resultId || !resultRef.current) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    resultRef.current.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
    document.getElementById("lab-verdict")?.focus({ preventScroll: true });
  }, [resultId]);

  const choose = (t: Track) => {
    abort.current?.abort();
    setPicked(t);
    setPlaying(false);
    router.replace(`/speed-lab?track=${encodeURIComponent(t.id)}${forceWsola ? "&stretcher=wsola" : ""}`, { scroll: false });
  };

  const paramLoading = !picked && !!paramId && paramTrack.isLoading;
  const paramFailed = !picked && !!paramId && paramTrack.error;

  return (
    <div className="container-page grid grid-cols-1 gap-8">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        {/* 1 — song */}
        <section aria-label="Pick a song" className="card bg-mist p-6 md:p-8">
          <Step n={1} title="Pick a song">
            Any song from the library. Its 30-second preview is what gets stretched.
          </Step>
          {track && (
            <div className="mb-4 rounded-2xl border border-ink bg-paper p-4" data-testid="selected-track">
              <p className="eyebrow text-ink-soft">Selected</p>
              <p className="mt-1 text-xl font-semibold leading-tight">{track.title}</p>
              <p className="text-ink-soft">
                {track.artist}
                {track.genre ? ` · ${track.genre}` : ""}
              </p>
              <TrackLinks track={track} className="mt-2" />
            </div>
          )}
          {paramLoading && <LoadingBlock label="Loading the song…" className="mb-4 min-h-24" />}
          {paramFailed && (
            <ErrorState error={paramTrack.error} title="That song could not be loaded" onRetry={() => void paramTrack.mutate()} compact className="mb-4" />
          )}
          <TrackPicker selectedId={trackId} onSelect={choose} />
        </section>

        {/* 2 — speed */}
        <section aria-label="Set the speed" className="card p-6 md:p-8">
          <Step n={2} title="Set the speed and pitch">
            Outer dial: tempo. Inner dial: pitch. By default they move independently, like a DJ&rsquo;s time-stretch; link
            them and it behaves like a tape speeding up.
          </Step>
          <SpeedPitchDial
            speed={speed}
            pitchSt={pitchSt}
            linked={linked}
            onSpeedChange={setSpeed}
            onPitchChange={setPitch}
            onLinkedChange={setLinked}
            spinning={playing}
          />

          <div className="mt-6 grid gap-3">
            {!track ? (
              <p className="rounded-2xl border border-dashed border-ink/50 bg-mist p-4 text-center text-ink-soft">
                Pick a song to hear it at {formatSpeed(speed)}
                {pitchSt ? `, ${formatPitch(pitchSt)}` : ""}.
              </p>
            ) : !audioUrl ? (
              <p className="rounded-2xl border border-ink bg-peaknet-wash p-4" data-testid="no-preview">
                This song has no preview audio yet, so it cannot be stretched here. Pick another song, or try
                again once previews are available.
              </p>
            ) : loadError ? (
              <ErrorState error={loadError} title="The preview could not be loaded" onRetry={() => setReload((n) => n + 1)} compact />
            ) : !audio ? (
              <p role="status" className="flex items-center justify-center gap-3 rounded-2xl border border-dashed border-ink/50 bg-mist p-4 text-ink-soft">
                <Spinner /> Loading the preview…
              </p>
            ) : stretchFailed ? (
              <ErrorState error={stretchFailed} title="The audio could not be stretched" compact />
            ) : (
              <>
                <BufferPlayer
                  samples={shown?.samples ?? null}
                  sampleRate={shown?.sampleRate ?? audio.sampleRate}
                  label={shown ? `${track.title} at ${formatSpeed(shown.speed)}${shown.pitchSt ? `, ${formatPitch(shown.pitchSt)}` : ""}` : "Rendering…"}
                  onPlayingChange={setPlaying}
                  onElement={setAudioEl}
                  onBeforePlay={beforePlay}
                />
                <p
                  role="status"
                  className="flex min-h-6 items-center gap-2 text-sm text-ink-soft"
                  data-testid="render-status"
                  data-method={upToDate && shown ? shown.method : undefined}
                >
                  {upToDate && shown ? (
                    <>
                      Rendered at {formatSpeed(shown.speed)} ({describeSpeed(shown.speed)}),{" "}
                      {shown.pitchSt ? `${formatPitch(shown.pitchSt)} (${describePitch(shown.pitchSt)})` : "pitch unchanged"} ·{" "}
                      {STRETCH_METHOD_LABEL[shown.method]}
                    </>
                  ) : (
                    <>
                      <Spinner size={16} /> Rendering {formatSpeed(speed)}
                      {pitchSt ? `, ${formatPitch(pitchSt)}` : ""}…
                    </>
                  )}
                </p>
              </>
            )}
          </div>
        </section>
      </div>

      {/* Singing avatar: lip-syncs to the stretched audio from step 2. Left out until a model is configured. */}
      {SINGER_MODEL_URL && (
        <SingingAvatarCard
          modelUrl={SINGER_MODEL_URL}
          audioEl={audioEl}
          playing={playing}
          speed={shown?.speed ?? speed}
          onTapReady={setLipsyncTap}
        />
      )}

      {/* 3 — identify */}
      <section aria-label="Identify an excerpt" className="card p-6 md:p-8">
        <Step n={3} title={`Identify ${CLIP_SECONDS} seconds of it`}>
          Both engines get the same stretched excerpt. They are not told the song or the speed — those are only
          used to mark the answers.
        </Step>
        {shown && track ? (
          <div className="grid gap-5">
            <WindowPicker
              audio={{ samples: shown.samples, sampleRate: shown.sampleRate }}
              windowS={Math.min(CLIP_SECONDS, shownTotal)}
              startS={excerptStart}
              onChange={(startS) => setExcerptChoice({ key: shown.key, startS })}
              label="Excerpt of the stretched audio"
              disabled={visibleRun.status === "working"}
            />
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void identifyExcerpt()}
                disabled={!upToDate || visibleRun.status === "working"}
              >
                {visibleRun.status === "working" ? (
                  <>
                    <Spinner size={18} /> Asking both engines…
                  </>
                ) : (
                  `Identify at ${formatSpeed(speed)}${pitchSt ? `, ${formatPitch(pitchSt)}` : ""}`
                )}
              </button>
              {visibleRun.status === "working" && (
                <button type="button" className="link" onClick={() => { abort.current?.abort(); setRun({ status: "idle" }); }}>
                  Cancel
                </button>
              )}
            </div>
          </div>
        ) : (
          <p className="rounded-2xl border border-dashed border-ink/50 bg-mist p-5 text-ink-soft">
            {track && audioUrl ? "Waiting for the stretched audio…" : "Pick a song with a preview first."}
          </p>
        )}
      </section>

      {visibleRun.status === "error" && (
        <ErrorState error={visibleRun.error} title="The clip could not be identified" onRetry={() => void identifyExcerpt()} />
      )}

      {visibleRun.status === "result" && (
        <div ref={resultRef} className="scroll-mt-24">
          <Scoreboard response={visibleRun.response} headingId="lab-verdict" />
        </div>
      )}

      {/* Sweep */}
      <section aria-labelledby="sweep-heading" className="mt-6">
        <SectionHeading id="sweep-heading" title="Speed sweep">
          The 15 time-stretch factors tested in the PeakNetFP paper, 0.5× to 2×, on the song you picked.
        </SectionHeading>
        <div className="card p-6 md:p-8">
          {track && audioUrl ? (
            <SweepPanel track={track} audio={audio} forceWsola={forceWsola} />
          ) : (
            <p className="rounded-2xl border border-dashed border-ink/50 bg-mist p-5 text-ink-soft">
              Pick a song with a preview to run the sweep. You can browse everything in the{" "}
              <Link href="/library" className="link">
                Library
              </Link>
              .
            </p>
          )}
        </div>
      </section>
    </div>
  );
}
