"use client";

import { scaleLinear } from "d3-scale";
import { useMemo, useState } from "react";
import type { EngineName } from "@/lib/api/types";
import { CHART, ChartTooltip, engineColor, niceTicks, useElementWidth, type TooltipState } from "./kit";

export interface ScatterPoint {
  x: number; // time in the clip (s)
  y: number; // time in the song (s)
  w?: number; // similarity 0..1 (PeakNetFP)
}

interface LineSpec {
  slope: number;
  intercept: number;
}

/**
 * Query time vs. song time for one engine's matches.
 * - `fit`: solid line (PeakNetFP's fitted line — its slope is the speed).
 * - `expected`: dashed slope-1 diagonal (what Classic needs to see).
 */
export function MatchScatter({
  engine,
  points,
  clipDuration,
  fit,
  expected,
  height = 260,
  ariaLabel,
}: {
  engine: EngineName;
  points: ScatterPoint[];
  clipDuration: number;
  fit?: LineSpec | null;
  expected?: LineSpec | null;
  height?: number;
  ariaLabel: string;
}) {
  const [ref, width] = useElementWidth();
  const [tip, setTip] = useState<(TooltipState & { index: number }) | null>(null);
  const margin = { top: 12, right: 14, bottom: 40, left: 46 };
  const color = engineColor(engine);

  const { xScale, yScale, xTicks, yTicks } = useMemo(() => {
    const xMax = Math.max(1, clipDuration);
    let lo = Infinity;
    let hi = -Infinity;
    for (const p of points) {
      if (p.y < lo) lo = p.y;
      if (p.y > hi) hi = p.y;
    }
    for (const l of [fit, expected]) {
      if (!l) continue;
      for (const x of [0, xMax]) {
        const y = l.slope * x + l.intercept;
        if (y < lo) lo = y;
        if (y > hi) hi = y;
      }
    }
    if (!Number.isFinite(lo)) {
      lo = 0;
      hi = 30;
    }
    const pad = Math.max(0.5, (hi - lo) * 0.08);
    lo = Math.max(0, lo - pad);
    hi = hi + pad;
    const xs = scaleLinear().domain([0, xMax]).range([margin.left, Math.max(margin.left + 10, width - margin.right)]);
    const ys = scaleLinear().domain([lo, hi]).range([height - margin.bottom, margin.top]);
    return { xScale: xs, yScale: ys, xTicks: niceTicks(0, xMax, width < 380 ? 4 : 6), yTicks: niceTicks(lo, hi, 5) };
  }, [points, fit, expected, clipDuration, width, height, margin.left, margin.right, margin.top, margin.bottom]);

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;
    let best = -1;
    let bestD = 28 * 28;
    for (let i = 0; i < points.length; i++) {
      const dx = xScale(points[i].x) - px;
      const dy = yScale(points[i].y) - py;
      const d = dx * dx + dy * dy;
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    }
    if (best < 0) {
      setTip(null);
      return;
    }
    const p = points[best];
    setTip({
      index: best,
      x: xScale(p.x),
      y: yScale(p.y),
      content: (
        <div className="num text-xs leading-relaxed">
          <div>
            <strong>{p.x.toFixed(2)} s</strong> in clip
          </div>
          <div>
            <strong>{p.y.toFixed(2)} s</strong> in song
          </div>
          {p.w !== undefined && (
            <div>
              similarity <strong>{p.w.toFixed(2)}</strong>
            </div>
          )}
        </div>
      ),
    });
  };

  const lineCoords = (l: LineSpec) => {
    const [x0, x1] = xScale.domain();
    return {
      x1: xScale(x0),
      y1: yScale(l.slope * x0 + l.intercept),
      x2: xScale(x1),
      y2: yScale(l.slope * x1 + l.intercept),
    };
  };

  const plotBottom = height - margin.bottom;
  const clipId = `clip-${engine}-scatter`;

  return (
    <div ref={ref} className="relative w-full" style={{ height }}>
      {width > 0 && (
        <svg
          width={width}
          height={height}
          role="img"
          aria-label={ariaLabel}
          onPointerMove={onMove}
          onPointerLeave={() => setTip(null)}
          className="absolute left-0 top-0 touch-pan-y select-none"
        >
          <defs>
            <clipPath id={clipId}>
              <rect
                x={margin.left}
                y={margin.top}
                width={Math.max(0, width - margin.left - margin.right)}
                height={plotBottom - margin.top}
              />
            </clipPath>
          </defs>
          {yTicks.map((t) => (
            <g key={`y${t}`}>
              <line x1={margin.left} x2={width - margin.right} y1={yScale(t)} y2={yScale(t)} stroke={CHART.grid} />
              <text x={margin.left - 8} y={yScale(t)} dy="0.32em" textAnchor="end" fontSize="11" fill={CHART.muted} fontFamily={CHART.font}>
                {t}
              </text>
            </g>
          ))}
          {xTicks.map((t) => (
            <g key={`x${t}`}>
              <line x1={xScale(t)} x2={xScale(t)} y1={margin.top} y2={plotBottom} stroke={CHART.grid} />
              <text x={xScale(t)} y={plotBottom + 16} textAnchor="middle" fontSize="11" fill={CHART.muted} fontFamily={CHART.font}>
                {t}
              </text>
            </g>
          ))}
          <line x1={margin.left} x2={width - margin.right} y1={plotBottom} y2={plotBottom} stroke={CHART.axis} />
          <text x={(margin.left + width - margin.right) / 2} y={height - 6} textAnchor="middle" fontSize="12" fill={CHART.soft}>
            time in your clip (s)
          </text>
          <text
            transform={`translate(12 ${(margin.top + plotBottom) / 2}) rotate(-90)`}
            textAnchor="middle"
            fontSize="12"
            fill={CHART.soft}
          >
            time in the song (s)
          </text>

          <g clipPath={`url(#${clipId})`}>
            {expected && (
              <line {...lineCoords(expected)} stroke={CHART.ink} strokeWidth="1.5" strokeDasharray="6 5" opacity="0.75" />
            )}
            {points.map((p, i) => {
              const cx = xScale(p.x);
              const cy = yScale(p.y);
              const op = p.w !== undefined ? 0.25 + 0.75 * Math.min(1, Math.max(0, (p.w - 0.35) / 0.55)) : 0.7;
              const active = tip?.index === i;
              if (engine === "classic") {
                return <circle key={i} cx={cx} cy={cy} r={active ? 5 : 3} fill={color} opacity={active ? 1 : op} />;
              }
              const k = active ? 6.5 : 4.6;
              return (
                <path
                  key={i}
                  d={`M${cx} ${cy - k} L${cx + k * 0.95} ${cy + k * 0.72} H${cx - k * 0.95} Z`}
                  fill={color}
                  opacity={active ? 1 : op}
                />
              );
            })}
            {fit && <line {...lineCoords(fit)} stroke={CHART.ink} strokeWidth="2" strokeLinecap="round" />}
          </g>
          {points.length === 0 && (
            <text x={(margin.left + width - margin.right) / 2} y={(margin.top + plotBottom) / 2} textAnchor="middle" fontSize="13" fill={CHART.muted}>
              no matches to plot
            </text>
          )}
        </svg>
      )}
      <ChartTooltip tip={tip} width={width} />
    </div>
  );
}
