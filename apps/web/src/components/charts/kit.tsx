"use client";

import { useCallback, useState, type ReactNode } from "react";
import type { EngineName } from "@/lib/api/types";
import { ENGINES } from "@/lib/site";

/** Chart tokens (kept in one place so every chart reads as one system). */
export const CHART = {
  ink: "#191A23",
  soft: "#4B4C57",
  muted: "#6B6C78",
  grid: "#E4E4E8",
  axis: "#B9BAC2",
  surface: "#FFFFFF",
  classic: ENGINES.classic.color,
  peaknet: ENGINES.peaknet.color,
  font: "var(--font-jetbrains-mono), ui-monospace, monospace",
} as const;

export function engineColor(engine: EngineName): string {
  return engine === "classic" ? CHART.classic : CHART.peaknet;
}

/** Observe an element's width so SVG charts can lay out responsively. */
export function useElementWidth<T extends HTMLElement = HTMLDivElement>() {
  const [width, setWidth] = useState(0);
  const ref = useCallback((node: T | null) => {
    if (!node) return;
    const observer = new ResizeObserver((entries) => {
      const w = Math.round(entries[0].contentRect.width);
      setWidth((prev) => (prev === w ? prev : w));
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

/** Engine marker for charts: circle (Classic) or triangle (PeakNetFP), with a surface ring. */
export function Marker({
  engine,
  x,
  y,
  r = 5,
  ring = CHART.surface,
  opacity = 1,
  hollow = false,
}: {
  engine: EngineName;
  x: number;
  y: number;
  r?: number;
  ring?: string;
  opacity?: number;
  hollow?: boolean;
}) {
  const color = engineColor(engine);
  const common = {
    fill: hollow ? CHART.surface : color,
    stroke: hollow ? color : ring,
    strokeWidth: 2,
    opacity,
  };
  if (engine === "classic") return <circle cx={x} cy={y} r={r} {...common} />;
  const k = r * 1.25;
  return (
    <path
      d={`M${x} ${y - k} L${x + k * 0.95} ${y + k * 0.72} H${x - k * 0.95} Z`}
      strokeLinejoin="round"
      {...common}
    />
  );
}

export interface TooltipState {
  x: number;
  y: number;
  content: ReactNode;
}

/** Floating readout. Positioned inside a `relative` chart wrapper; never the only way to read a value. */
export function ChartTooltip({ tip, width }: { tip: TooltipState | null; width: number }) {
  if (!tip) return null;
  const flip = tip.x > width * 0.6;
  return (
    <div
      role="presentation"
      className="pointer-events-none absolute z-10 min-w-32 rounded-xl border border-ink bg-paper px-3 py-2 text-sm shadow-hard-sm"
      style={{
        left: flip ? undefined : tip.x + 14,
        right: flip ? width - tip.x + 14 : undefined,
        top: Math.max(0, tip.y - 12),
      }}
    >
      {tip.content}
    </div>
  );
}

/** Line key for tooltips and legends: a short stroke with the engine's marker on it. */
export function SeriesKey({ engine, dashed = false }: { engine: EngineName; dashed?: boolean }) {
  return (
    <svg width="26" height="14" viewBox="0 0 26 14" aria-hidden style={{ flex: "none" }}>
      <line
        x1="1"
        y1="7"
        x2="25"
        y2="7"
        stroke={engineColor(engine)}
        strokeWidth="2"
        strokeDasharray={dashed ? "4 3" : undefined}
      />
      <Marker engine={engine} x={13} y={7} r={4} />
    </svg>
  );
}

export function Legend({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-sm text-ink-soft">{children}</div>;
}

export function LegendItem({ swatch, children }: { swatch: ReactNode; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-2">
      {swatch}
      <span>{children}</span>
    </span>
  );
}

/** Linear blend of two #rrggbb colours. */
export function mixHex(a: string, b: string, t: number): string {
  const pa = [1, 3, 5].map((i) => parseInt(a.slice(i, i + 2), 16));
  const pb = [1, 3, 5].map((i) => parseInt(b.slice(i, i + 2), 16));
  const c = pa.map((v, i) => Math.round(v + (pb[i] - v) * Math.min(1, Math.max(0, t))));
  return `#${c.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
}

/** "Nice" tick values for a linear axis. */
export function niceTicks(min: number, max: number, target = 5): number[] {
  const span = max - min || 1;
  const raw = span / target;
  const pow = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * pow).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-6; v += step) {
    out.push(Number(v.toFixed(10)));
  }
  return out;
}
