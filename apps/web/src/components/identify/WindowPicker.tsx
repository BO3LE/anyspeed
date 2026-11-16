"use client";

import { useCallback, useEffect, useMemo, useRef } from "react";
import type { PcmAudio } from "@/lib/audio/decode";
import { waveformEnvelope } from "@/lib/audio/excerpt";
import { formatClock } from "@/lib/format";
import { useElementWidth } from "../charts/kit";

/**
 * Waveform overview with a movable window. Drag on the waveform or use the
 * slider (arrow keys) to choose which part of a longer recording to send.
 */
export function WindowPicker({
  audio,
  windowS,
  startS,
  onChange,
  disabled = false,
  label = "Start of the clip to identify",
  accent = "#B9FF66",
}: {
  audio: PcmAudio;
  windowS: number;
  startS: number;
  onChange: (startS: number) => void;
  disabled?: boolean;
  label?: string;
  accent?: string;
}) {
  const [wrapRef, width] = useElementWidth();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const dragging = useRef(false);
  const totalS = audio.samples.length / audio.sampleRate;
  const maxStart = Math.max(0, totalS - windowS);
  const height = 96;

  const columns = Math.max(1, Math.floor(width / 3));
  const envelope = useMemo(() => waveformEnvelope(audio.samples, columns), [audio.samples, columns]);
  const peak = useMemo(() => {
    let m = 1e-4;
    for (let i = 0; i < envelope.length; i++) m = Math.max(m, Math.abs(envelope[i]));
    return m;
  }, [envelope]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || width === 0) return;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    const x0 = (startS / totalS) * width;
    const x1 = (Math.min(totalS, startS + windowS) / totalS) * width;
    ctx.fillStyle = accent;
    ctx.beginPath();
    ctx.roundRect(x0, 0, Math.max(4, x1 - x0), height, 10);
    ctx.fill();

    const mid = height / 2;
    const scale = (height / 2 - 6) / peak;
    for (let c = 0; c < columns; c++) {
      const x = c * 3;
      const inside = x + 2 >= x0 && x <= x1;
      const lo = envelope[c * 2] * scale;
      const hi = envelope[c * 2 + 1] * scale;
      ctx.fillStyle = inside ? "#191A23" : "#9A9BA6";
      ctx.fillRect(x, mid - hi, 2, Math.max(2, hi - lo));
    }
    ctx.strokeStyle = "#191A23";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.roundRect(x0 + 1, 1, Math.max(4, x1 - x0) - 2, height - 2, 10);
    ctx.stroke();
  }, [envelope, columns, width, startS, windowS, totalS, peak, accent]);

  const moveTo = useCallback(
    (clientX: number, target: HTMLElement) => {
      const rect = target.getBoundingClientRect();
      const t = ((clientX - rect.left) / rect.width) * totalS - windowS / 2;
      onChange(Math.round(Math.min(maxStart, Math.max(0, t)) * 10) / 10);
    },
    [maxStart, onChange, totalS, windowS],
  );

  return (
    <div className="grid gap-3">
      <div
        ref={wrapRef}
        className={`overflow-hidden rounded-2xl border border-ink bg-mist ${disabled ? "opacity-60" : "cursor-grab active:cursor-grabbing"}`}
        style={{ height, touchAction: "pan-y" }}
        onPointerDown={(e) => {
          if (disabled) return;
          dragging.current = true;
          e.currentTarget.setPointerCapture(e.pointerId);
          moveTo(e.clientX, e.currentTarget);
        }}
        onPointerMove={(e) => {
          if (dragging.current) moveTo(e.clientX, e.currentTarget);
        }}
        onPointerUp={() => {
          dragging.current = false;
        }}
        onPointerCancel={() => {
          dragging.current = false;
        }}
      >
        <canvas ref={canvasRef} aria-hidden className="block h-full w-full" />
      </div>
      <label className="grid gap-1.5">
        <span className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
          <span className="font-medium">{label}</span>
          <span className="num">
            {formatClock(startS)} – {formatClock(Math.min(totalS, startS + windowS))} of {formatClock(totalS)}
          </span>
        </span>
        <input
          type="range"
          min={0}
          max={maxStart}
          step={0.1}
          value={Math.min(startS, maxStart)}
          disabled={disabled || maxStart === 0}
          onChange={(e) => onChange(Number(e.target.value))}
          aria-valuetext={`${formatClock(startS)} to ${formatClock(Math.min(totalS, startS + windowS))}`}
          className="h-8 w-full"
        />
      </label>
    </div>
  );
}
