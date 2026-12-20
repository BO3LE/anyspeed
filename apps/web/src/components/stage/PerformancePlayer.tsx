"use client";

import { useLayoutEffect, useRef, useState } from "react";
import { PauseIcon, PlayIcon } from "@/components/ui/Icons";
import { formatClock } from "@/lib/format";
import type { StagePerformance } from "@/lib/stage/manifest";
import { showFile, toggleInTap } from "@/lib/stage/playback";

/**
 * Plays the chosen performance through a plain <audio> element: the same on phones and laptops, and the
 * only clock the avatar needs.
 *
 * The element lives as long as the Stage does and is never remounted. Safari and iPhones only start
 * sound from inside a tap, on an element they already know; the Stage's handlers give this element its
 * new file and start it in the same tap (lib/stage/playback.ts). The file is therefore set from code,
 * not through a `src` prop: React setting `src` again after such a tap would restart the load and stop
 * the sound.
 */
export function PerformancePlayer({
  performance,
  onElement,
  onPlayingChange,
  onSeek,
}: {
  /** Null while there is nothing to play: the element stays, the controls are hidden. */
  performance: StagePerformance | null;
  onElement: (element: HTMLAudioElement | null) => void;
  onPlayingChange: (playing: boolean) => void;
  /** Called after the position changes while paused, so the stage can redraw. */
  onSeek?: () => void;
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [failed, setFailed] = useState(false);
  const duration = performance?.duration_s ?? 0;
  const title = performance?.source.title ?? "";
  const src = performance?.audio_src ?? null;

  // A performance chosen without a tap that starts it (the first one, or a switch while paused) is put
  // on the element here. After a tap that already did so this finds the file in place and does nothing.
  useLayoutEffect(() => {
    const element = audioRef.current;
    if (!element) return;
    if (src === null) element.pause();
    else showFile(element, src);
  }, [src]);

  const report = (now: boolean) => {
    setPlaying(now);
    onPlayingChange(now);
  };
  const toggle = () => {
    if (audioRef.current) void toggleInTap(audioRef.current);
  };

  return (
    <div className="flex items-center gap-3 rounded-2xl border border-ink bg-paper p-2.5" hidden={performance === null} data-testid="stage-player">
      <audio
        ref={(node) => {
          audioRef.current = node;
          onElement(node);
        }}
        preload="auto"
        onPlay={() => report(true)}
        onPause={() => report(false)}
        onEnded={() => report(false)}
        onEmptied={() => {
          // A new file: the old one's position and any earlier failure no longer apply.
          setTime(0);
          setFailed(false);
          report(false);
          onSeek?.();
        }}
        onError={() => {
          setFailed(true);
          report(false);
        }}
        onCanPlay={(event) => {
          // For measuring: when the first performance could be played, in milliseconds since the page was opened.
          const box = event.currentTarget.parentElement;
          if (box && !box.dataset.playableMs) box.dataset.playableMs = String(Math.round(window.performance.now()));
        }}
        onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
      />
      <button
        type="button"
        onClick={toggle}
        disabled={failed}
        data-testid="stage-play"
        className="grid size-12 flex-none place-items-center rounded-full border border-ink bg-lime shadow-hard-sm transition-transform hover:-translate-y-0.5 active:translate-y-0.5 disabled:opacity-50"
      >
        {playing ? <PauseIcon size={22} /> : <PlayIcon size={22} />}
        <span className="sr-only">{playing ? `Pause ${title}` : `Play ${title}`}</span>
      </button>
      <label className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="flex min-w-0 items-baseline justify-between gap-2 text-sm">
          <span className="min-w-0 truncate font-medium" role={failed ? "alert" : undefined}>
            {failed ? "This audio could not be loaded" : title}
          </span>
          <span className="num flex-none text-ink-soft">
            {formatClock(time)} / {formatClock(duration)}
          </span>
        </span>
        <input
          type="range"
          min={0}
          max={duration}
          step={0.05}
          value={Math.min(time, duration)}
          disabled={failed}
          aria-label={`Seek in ${title}`}
          aria-valuetext={`${formatClock(time)} of ${formatClock(duration)}`}
          onChange={(event) => {
            const next = Number(event.target.value);
            setTime(next);
            if (audioRef.current) audioRef.current.currentTime = next;
            onSeek?.();
          }}
          className="h-6 w-full"
        />
      </label>
    </div>
  );
}
