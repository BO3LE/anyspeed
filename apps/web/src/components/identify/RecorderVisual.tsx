"use client";

import { useEffect, useRef, useState } from "react";
import { CLIP_SECONDS } from "@/lib/audio/excerpt";
import { useElementWidth } from "../charts/kit";
import { StopIcon } from "../ui/Icons";

export interface LevelStore {
  /** One peak value (0..1) per captured chunk. */
  peaks: number[];
  /** Seconds each entry of `peaks` ends at. */
  times: number[];
  rms: number;
  seconds: number;
}

export function emptyLevels(): LevelStore {
  return { peaks: [], times: [], rms: 0, seconds: 0 };
}

const RING_R = 86;
const RING_C = 2 * Math.PI * RING_R;

/**
 * Listening state: a countdown ring around the stop button, a halo that
 * breathes with the input level, and a waveform that fills left to right
 * over the 10 seconds. Driven by requestAnimationFrame from a mutable store,
 * so React does not re-render per audio chunk.
 */
export function RecorderVisual({
  levels,
  onStop,
}: {
  levels: React.RefObject<LevelStore>;
  onStop: () => void;
}) {
  const [wrapRef, width] = useElementWidth();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const haloRef = useRef<HTMLSpanElement | null>(null);
  const ringRef = useRef<SVGCircleElement | null>(null);
  const [remaining, setRemaining] = useState(CLIP_SECONDS);
  const [heard, setHeard] = useState(true);
  const height = 72;

  useEffect(() => {
    let raf = 0;
    let lastShown = -1;
    let smooth = 0;
    const draw = () => {
      const store = levels.current;
      const progress = Math.min(1, store.seconds / CLIP_SECONDS);
      // Halo follows the level with a fast attack and slow release.
      const target = Math.min(1, store.rms * 6);
      smooth = target > smooth ? target : smooth * 0.9 + target * 0.1;
      if (haloRef.current) haloRef.current.style.transform = `scale(${1 + smooth * 0.35})`;
      if (ringRef.current) ringRef.current.style.strokeDashoffset = String(RING_C * (1 - progress));

      const left = Math.max(0, Math.ceil(CLIP_SECONDS - store.seconds));
      if (left !== lastShown) {
        lastShown = left;
        setRemaining(left);
        // After two seconds of pure silence, say so.
        if (store.seconds > 2) {
          let max = 0;
          for (const p of store.peaks) if (p > max) max = p;
          setHeard(max > 0.003);
        }
      }

      const canvas = canvasRef.current;
      if (canvas && width > 0) {
        const dpr = window.devicePixelRatio || 1;
        if (canvas.width !== Math.round(width * dpr)) {
          canvas.width = Math.round(width * dpr);
          canvas.height = Math.round(height * dpr);
        }
        const ctx = canvas.getContext("2d");
        if (ctx) {
          ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
          ctx.clearRect(0, 0, width, height);
          const bars = Math.max(1, Math.floor(width / 5));
          const mid = height / 2;
          let cursor = 0;
          for (let b = 0; b < bars; b++) {
            const tEnd = ((b + 1) / bars) * CLIP_SECONDS;
            let peak = 0;
            let any = false;
            while (cursor < store.times.length && store.times[cursor] <= tEnd) {
              if (store.peaks[cursor] > peak) peak = store.peaks[cursor];
              cursor++;
              any = true;
            }
            const x = b * 5;
            if (any) {
              const h = Math.max(3, Math.min(1, Math.sqrt(peak) * 1.4) * (height - 8));
              ctx.fillStyle = "#191A23";
              ctx.fillRect(x, mid - h / 2, 3, h);
            } else {
              ctx.fillStyle = "rgba(25,26,35,0.22)";
              ctx.fillRect(x, mid - 1.5, 3, 3);
            }
          }
        }
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [levels, width]);

  return (
    <div className="grid justify-items-center gap-6">
      <div className="relative grid size-[212px] place-items-center">
        <span ref={haloRef} aria-hidden className="absolute inset-4 rounded-full bg-ink/15 will-change-transform" />
        <svg viewBox="0 0 200 200" className="absolute inset-0 -rotate-90" aria-hidden>
          <circle cx="100" cy="100" r={RING_R} fill="none" stroke="#191A23" strokeOpacity="0.15" strokeWidth="8" />
          <circle
            ref={ringRef}
            cx="100"
            cy="100"
            r={RING_R}
            fill="none"
            stroke="#191A23"
            strokeWidth="8"
            strokeLinecap="round"
            strokeDasharray={RING_C}
            strokeDashoffset={RING_C}
          />
        </svg>
        <button
          type="button"
          onClick={onStop}
          className="relative grid size-36 place-items-center rounded-full border border-ink bg-paper shadow-hard-sm transition-transform hover:-translate-y-0.5 active:translate-y-0.5"
        >
          <span className="grid justify-items-center gap-1">
            <span className="num text-5xl font-semibold leading-none" aria-hidden>
              {remaining}
            </span>
            <span className="inline-flex items-center gap-1.5 text-sm font-medium">
              <StopIcon size={14} /> Stop now
            </span>
          </span>
          <span className="sr-only">Stop listening and identify what was recorded so far</span>
        </button>
      </div>

      <div className="w-full">
        <div ref={wrapRef} style={{ height }} className="w-full">
          <canvas ref={canvasRef} aria-hidden className="block h-full w-full" />
        </div>
        <p role="status" className="mt-2 text-center font-medium">
          {heard ? "Listening… hold your device near the music." : "I can't hear anything yet — is the microphone muted?"}
        </p>
      </div>
    </div>
  );
}
