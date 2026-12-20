"use client";

import { useRef, useState } from "react";
import { PauseIcon, PlayIcon } from "@/components/ui/Icons";
import { formatClock } from "@/lib/format";
import type { StagePerformance } from "@/lib/stage/manifest";

/**
 * Plays one performance through a plain <audio> element: the same on phones and laptops, and the only
 * clock the avatar needs. Mount it with `key={performance.id}` so each performance starts clean.
 */
export function PerformancePlayer({
  performance,
  autoPlay,
  onElement,
  onPlayingChange,
  onSeek,
}: {
  performance: StagePerformance;
  /** Start as soon as it can (after the visitor chose this performance or switched persona mid-song). */
  autoPlay: boolean;
  onElement: (element: HTMLAudioElement | null) => void;
  onPlayingChange: (playing: boolean) => void;
  /** Called after the position changes while paused, so the stage can redraw. */
  onSeek?: () => void;
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [failed, setFailed] = useState(false);
  const duration = performance.duration_s;
  const title = performance.source.title;

  const report = (now: boolean) => {
    setPlaying(now);
    onPlayingChange(now);
  };
  const toggle = () => {
    const element = audioRef.current;
    if (!element) return;
    if (element.paused) void element.play().catch(() => report(false));
    else element.pause();
  };

  return (
    <div className="flex items-center gap-3 rounded-2xl border border-ink bg-paper p-2.5">
      <audio
        ref={(node) => {
          audioRef.current = node;
          onElement(node);
        }}
        src={performance.audio_src}
        preload="auto"
        autoPlay={autoPlay}
        onPlay={() => report(true)}
        onPause={() => report(false)}
        onEnded={() => report(false)}
        onError={() => {
          setFailed(true);
          report(false);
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
          <span className="min-w-0 truncate font-medium">{failed ? "This audio could not be loaded" : title}</span>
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
