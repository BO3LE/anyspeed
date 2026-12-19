"use client";

import { useEffect, useRef, useState } from "react";
import { wavBlob } from "@/lib/audio/wav";
import { formatClock } from "@/lib/format";
import { PauseIcon, PlayIcon } from "../ui/Icons";

/**
 * Plays a rendered PCM buffer through a plain <audio> element (as a WAV blob),
 * so playback works the same on phones and laptops.
 */
export function BufferPlayer({
  samples,
  sampleRate,
  label,
  disabled = false,
  onPlayingChange,
  onElement,
  onBeforePlay,
}: {
  samples: Float32Array | null;
  sampleRate: number;
  label: string;
  disabled?: boolean;
  onPlayingChange?: (playing: boolean) => void;
  /** Hands the <audio> element to the parent (e.g. for the lip-sync analyser). */
  onElement?: (el: HTMLAudioElement | null) => void;
  /**
   * Runs inside the play button's click, just before playback starts: the one place where
   * Safari lets an AudioContext be started (the lip-sync analyser needs that).
   */
  onBeforePlay?: (el: HTMLAudioElement) => void;
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const duration = samples ? samples.length / sampleRate : 0;
  const notify = useRef(onPlayingChange);
  useEffect(() => {
    notify.current = onPlayingChange;
  }, [onPlayingChange]);

  useEffect(() => {
    onElement?.(audioRef.current);
    return () => onElement?.(null);
  }, [onElement]);

  // (Re)load the element whenever the buffer changes; free the blob afterwards.
  useEffect(() => {
    const el = audioRef.current;
    if (!el || !samples) return;
    const url = URL.createObjectURL(wavBlob(samples, sampleRate));
    el.src = url;
    el.load();
    return () => {
      el.pause();
      el.removeAttribute("src");
      el.load();
      URL.revokeObjectURL(url);
      setPlaying(false);
      setTime(0);
      notify.current?.(false);
    };
  }, [samples, sampleRate]);

  const toggle = () => {
    const el = audioRef.current;
    if (!el || !samples) return;
    if (el.paused) {
      onBeforePlay?.(el);
      void el.play().catch(() => setPlaying(false));
    } else el.pause();
  };

  return (
    <div className="flex items-center gap-3 rounded-2xl border border-ink bg-paper p-2.5">
      <audio
        ref={audioRef}
        preload="auto"
        onPlay={() => {
          setPlaying(true);
          notify.current?.(true);
        }}
        onPause={() => {
          setPlaying(false);
          notify.current?.(false);
        }}
        onEnded={() => {
          setPlaying(false);
          notify.current?.(false);
        }}
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
      />
      <button
        type="button"
        onClick={toggle}
        disabled={disabled || !samples}
        className="grid size-12 flex-none place-items-center rounded-full border border-ink bg-lime shadow-hard-sm transition-transform hover:-translate-y-0.5 active:translate-y-0.5 disabled:opacity-50"
      >
        {playing ? <PauseIcon size={22} /> : <PlayIcon size={22} />}
        <span className="sr-only">{playing ? `Pause ${label}` : `Play ${label}`}</span>
      </button>
      <label className="grid min-w-0 flex-1 gap-0.5">
        <span className="flex items-baseline justify-between gap-2 text-sm">
          <span className="truncate font-medium">{label}</span>
          <span className="num flex-none text-ink-soft">
            {formatClock(time)} / {formatClock(duration)}
          </span>
        </span>
        <input
          type="range"
          min={0}
          max={duration || 1}
          step={0.1}
          value={Math.min(time, duration)}
          disabled={disabled || !samples}
          aria-label={`Seek in ${label}`}
          aria-valuetext={`${formatClock(time)} of ${formatClock(duration)}`}
          onChange={(e) => {
            const t = Number(e.target.value);
            setTime(t);
            if (audioRef.current) audioRef.current.currentTime = t;
          }}
          className="h-6 w-full"
        />
      </label>
    </div>
  );
}
