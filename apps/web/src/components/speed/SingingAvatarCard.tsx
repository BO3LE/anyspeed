"use client";

/**
 * The Speed Lab's singer: one 3D character whose mouth follows the stretched song.
 *
 * This card used to pass the <audio> element through a Web Audio analyser. The sound then depended on
 * an AudioContext, which is silent on a phone unless the very tap that presses play starts it. Now
 * nothing is connected to the sound: the card reads the WAV the player is playing, works out a loudness
 * track from its samples (lib/audio/lipsync.ts), and moves the character against `audio.currentTime`
 * with the same logic and the same canvas as the Stage (lib/stage, components/stage).
 */
import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef, useState, type PointerEvent, type RefObject } from "react";
import { useOnScreen, usePageVisible, useReducedMotion } from "@/components/stage/hooks";
import { createStageLive, HEAD_FRAMING, type CastMember, type StageLive } from "@/components/stage/StageCanvas";
import { tracksFromUrl } from "@/lib/audio/lipsync";
import { formatSpeed } from "@/lib/speeds";
import type { ExpressionPreset } from "@/lib/stage/expression";
import { STAGE_PERSONAS } from "@/lib/stage/personas";

const StageCanvas = dynamic(() => import("@/components/stage/StageCanvas"), { ssr: false });

/** How a model that is not one of the personas carries a song. */
const PLAIN_PRESET: ExpressionPreset = {
  preset: "plain", brow_pitch: 0, brow_energy: 0.2, brow_furrow: 0, eye_wide: 0.2, eye_squint: 0.2, lid_drop: 0.2,
  head_nod: 0.04, head_lift: 0.03, head_sway: 0.05, head_tilt: 0, sway_hz: 0.3, blink_every_s: [3, 5], idle_smile: 0.2,
};

export function SingingAvatarCard({
  modelUrl,
  audioEl,
  playing,
  speed,
}: {
  /** The singer's .glb, served by this site: one of /models/personas/<id>.glb, or any model with `viseme_*` shape keys. */
  modelUrl: string;
  /** The element playing the stretched song. Only its address and its clock are read. */
  audioEl: HTMLAudioElement | null;
  playing: boolean;
  speed: number;
  /**
   * No longer used, and never called. It handed the parent a function to run inside the play click, to
   * start the Web Audio analyser this card no longer has. Kept so that existing callers still compile.
   */
  onTapReady?: (tap: ((el: HTMLMediaElement) => void) | null) => void;
}) {
  const known = STAGE_PERSONAS.find((p) => p.avatar.model_url === modelUrl);
  const preset = known?.avatar.expression ?? PLAIN_PRESET;
  const cast: readonly CastMember[] = useMemo(() => [{ id: "singer", modelUrl, preset }], [modelUrl, preset]);

  const box = useRef<HTMLDivElement>(null);
  const live = useRef<StageLive>(null);
  if (live.current === null) live.current = createStageLive();
  const [canvas, setCanvas] = useState<"loading" | "ready" | "failed">("loading");
  const reducedMotion = useReducedMotion();
  const pageVisible = usePageVisible();
  const onScreen = useOnScreen(box);

  // Read the loudness of whatever the element is playing, again each time it is given a new file.
  useEffect(() => {
    const state = live.current!;
    state.audio = audioEl;
    if (!audioEl) return;
    let request: AbortController | null = null;
    const read = () => {
      request?.abort();
      state.visemes = null;
      state.expression = null;
      const address = audioEl.currentSrc || audioEl.src;
      if (!address) return;
      request = new AbortController();
      void tracksFromUrl(address, request.signal).then((tracks) => {
        if (!tracks || (audioEl.currentSrc || audioEl.src) !== address) return;
        state.visemes = tracks.visemes;
        state.expression = tracks.expression;
        state.redraw?.();
      });
    };
    read();
    audioEl.addEventListener("loadedmetadata", read);
    audioEl.addEventListener("emptied", read);
    return () => {
      request?.abort();
      audioEl.removeEventListener("loadedmetadata", read);
      audioEl.removeEventListener("emptied", read);
      state.audio = null;
      state.visemes = null;
      state.expression = null;
    };
  }, [audioEl]);

  useEffect(() => {
    const state = live.current!;
    state.playing = playing;
    state.visible = pageVisible && onScreen;
    state.reducedMotion = reducedMotion;
    if (reducedMotion) state.look = [0, 0];
    state.redraw?.();
  }, [playing, pageVisible, onScreen, reducedMotion]);

  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (reducedMotion) return;
    const area = event.currentTarget.getBoundingClientRect();
    live.current!.look = [((event.clientX - area.left) / area.width) * 2 - 1, ((event.clientY - area.top) / area.height) * 2 - 1];
    live.current!.redraw?.();
  };
  const onPointerLeave = () => {
    live.current!.look = [0, 0];
    live.current!.redraw?.();
  };

  const who = known ? known.avatar.description : "A 3D singer.";
  return (
    <section aria-label="Singing avatar" className="card p-4 md:p-5">
      <div className="mb-3 flex items-center justify-between gap-3">
        <p className="eyebrow text-ink-soft">
          Singer{known ? ` · ${known.persona.name}` : ""} · {formatSpeed(speed)}
        </p>
        <span
          role="status"
          className={`num inline-flex items-center gap-2 rounded-full border border-ink px-3 py-1 text-xs font-semibold tracking-widest ${
            playing ? "bg-lime" : "bg-mist"
          }`}
        >
          <span aria-hidden className={`size-2 rounded-full ${playing ? "animate-pulse bg-ink" : "bg-ink/30"}`} />
          {playing ? "SINGING" : "IDLE"}
        </span>
      </div>
      <div
        ref={box}
        role="img"
        aria-label={`${who} ${playing ? "Moving with the stretched song." : "Waiting for the song to play."}`}
        onPointerMove={onPointerMove}
        onPointerLeave={onPointerLeave}
        className="relative h-64 w-full overflow-hidden rounded-2xl border border-ink sm:h-72"
        style={{ background: known ? `radial-gradient(80% 90% at 50% 35%, ${known.avatar.colors.glow}55, ${known.avatar.colors.backdrop})` : undefined }}
      >
        {canvas !== "failed" && (
          <StageCanvas
            cast={cast}
            activeId="singer"
            liveRef={live as RefObject<StageLive>}
            glow={known?.avatar.colors.glow ?? "#ffffff"}
            framing={HEAD_FRAMING}
            onReady={() => setCanvas("ready")}
            onError={(problem) => {
              console.warn(`Singer model failed (${modelUrl}):`, problem.message);
              // Not during the canvas's own render: taking the canvas away has to wait for it to finish.
              queueMicrotask(() => setCanvas("failed"));
            }}
          />
        )}
        {canvas !== "ready" && (
          <p role={canvas === "loading" ? "status" : undefined} className={`absolute inset-0 grid place-items-center p-6 text-center ${known ? "text-paper/85" : "text-ink-soft"}`}>
            {canvas === "loading" ? "Loading the singer…" : "The singer could not be shown: 3D is not available in this browser, or the model did not load."}
          </p>
        )}
      </div>
      <p className="mt-2 text-sm text-ink-soft">The mouth follows the loudness of the song, read from the audio file itself. A song is a full mix, so it does not follow the words.</p>
    </section>
  );
}
