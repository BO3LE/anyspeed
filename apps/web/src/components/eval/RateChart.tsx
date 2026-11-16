"use client";

import { scaleLinear, scaleLog } from "d3-scale";
import { line as d3line } from "d3-shape";
import { useState } from "react";
import type { EngineName } from "@/lib/api/types";
import { ENGINES } from "@/lib/site";
import { formatSpeedTick } from "@/lib/speeds";
import { formatRateCell } from "./HeatTable";
import { CHART, ChartTooltip, engineColor, Marker, niceTicks, SeriesKey, useElementWidth } from "../charts/kit";

type Series = (number | null)[];

function tickLabels(speeds: number[], width: number): number[] {
  const wanted =
    width >= 760
      ? [0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.4, 1.6, 1.8, 2]
      : width >= 480
        ? [0.5, 0.6, 0.8, 1, 1.2, 1.6, 2]
        : [0.5, 0.7, 1, 1.4, 2];
  return speeds.filter((s) => wanted.some((w) => Math.abs(w - s) < 1e-6));
}

/**
 * A rate (0..1) against playback speed for both engines.
 * The speed axis is logarithmic and centred on 1×, so "half speed" and
 * "double speed" sit the same distance from the middle.
 */
export function RateChart({
  speeds,
  series,
  queries,
  yMax = 1,
  height = 380,
  yLabel,
  ariaLabel,
  formatValue = (v) => `${formatRateCell(v)}%`,
}: {
  speeds: number[];
  series: Record<EngineName, Series>;
  queries?: Partial<Record<EngineName, Series>>;
  yMax?: number;
  height?: number;
  yLabel: string;
  ariaLabel: string;
  formatValue?: (v: number) => string;
}) {
  const [ref, width] = useElementWidth();
  const [active, setActive] = useState<number | null>(null);
  const wide = width >= 640;
  const margin = { top: 26, right: wide ? 96 : 16, bottom: 46, left: 50 };
  const plotBottom = height - margin.bottom;

  const x = scaleLog()
    .domain([speeds[0], speeds[speeds.length - 1]])
    .range([margin.left + 14, Math.max(margin.left + 30, width - margin.right - 14)]);
  const y = scaleLinear().domain([0, yMax]).range([plotBottom, margin.top]);
  const yTicks = yMax === 1 ? [0, 0.25, 0.5, 0.75, 1] : niceTicks(0, yMax, 4);
  const labels = tickLabels(speeds, width);
  const engines: EngineName[] = ["classic", "peaknet"];

  const path = (values: Series) =>
    d3line<number | null>()
      .defined((v) => v !== null)
      .x((_, i) => x(speeds[i]))
      .y((v) => y(v ?? 0))(values) ?? "";

  const nearest = (clientX: number, target: Element) => {
    const px = clientX - target.getBoundingClientRect().left;
    let best = 0;
    let bestD = Infinity;
    speeds.forEach((s, i) => {
      const d = Math.abs(x(s) - px);
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    });
    return best;
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    const last = speeds.length - 1;
    if (e.key === "ArrowRight") setActive((i) => Math.min(last, (i ?? -1) + 1));
    else if (e.key === "ArrowLeft") setActive((i) => Math.max(0, (i ?? speeds.length) - 1));
    else if (e.key === "Home") setActive(0);
    else if (e.key === "End") setActive(last);
    else if (e.key === "Escape") setActive(null);
    else return;
    e.preventDefault();
  };

  // End-of-line labels, nudged apart only when there is room to keep them attached.
  const lastIndex = speeds.length - 1;
  const ends = engines
    .map((e) => ({ engine: e, v: series[e][lastIndex] }))
    .filter((d): d is { engine: EngineName; v: number } => d.v !== null);
  const showEndLabels = wide && (ends.length < 2 || Math.abs(y(ends[0].v) - y(ends[1].v)) >= 18);

  const tip =
    active !== null
      ? {
          x: x(speeds[active]),
          y: margin.top + 6,
          content: (
            <div className="grid gap-1">
              <div className="num text-xs text-ink-soft">speed {formatSpeedTick(speeds[active])}</div>
              {engines.map((e) => {
                const v = series[e][active];
                const n = queries?.[e]?.[active];
                return (
                  <div key={e} className="flex items-center gap-2">
                    <SeriesKey engine={e} />
                    <strong className="num">{v === null ? "n/a" : formatValue(v)}</strong>
                    <span className="text-ink-soft">{ENGINES[e].name}</span>
                    {n ? <span className="num text-xs text-ink-soft">n={n}</span> : null}
                  </div>
                );
              })}
            </div>
          ),
        }
      : null;

  return (
    <div
      ref={ref}
      className="relative w-full rounded-xl"
      style={{ height }}
      tabIndex={0}
      role="group"
      aria-label={`${ariaLabel} Use the left and right arrow keys to read values.`}
      onKeyDown={onKeyDown}
      onBlur={() => setActive(null)}
    >
      {width > 0 && (
        <svg
          width={width}
          height={height}
          role="img"
          aria-label={ariaLabel}
          className="absolute left-0 top-0 touch-pan-y select-none"
          onPointerMove={(e) => setActive(nearest(e.clientX, e.currentTarget))}
          onPointerDown={(e) => setActive(nearest(e.clientX, e.currentTarget))}
          onPointerLeave={() => setActive(null)}
        >
          {yTicks.map((t) => (
            <g key={t}>
              <line x1={margin.left} x2={width - margin.right} y1={y(t)} y2={y(t)} stroke={CHART.grid} />
              <text x={margin.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize="12" fill={CHART.muted} fontFamily={CHART.font}>
                {yMax === 1 ? `${Math.round(t * 100)}%` : `${(t * 100).toFixed(t * 100 < 10 && t !== 0 ? 1 : 0)}%`}
              </text>
            </g>
          ))}

          {/* 1× reference */}
          <line x1={x(1)} x2={x(1)} y1={margin.top - 4} y2={plotBottom} stroke={CHART.axis} />
          <text x={x(1)} y={margin.top - 10} textAnchor="middle" fontSize="11.5" fill={CHART.soft}>
            original speed
          </text>

          <line x1={margin.left} x2={width - margin.right} y1={plotBottom} y2={plotBottom} stroke={CHART.axis} />
          {speeds.map((s) => (
            <line key={s} x1={x(s)} x2={x(s)} y1={plotBottom} y2={plotBottom + 5} stroke={CHART.axis} />
          ))}
          {labels.map((s) => (
            <text key={s} x={x(s)} y={plotBottom + 20} textAnchor="middle" fontSize="12" fill={CHART.muted} fontFamily={CHART.font}>
              {formatSpeedTick(s)}
            </text>
          ))}
          <text x={(margin.left + width - margin.right) / 2} y={height - 6} textAnchor="middle" fontSize="12.5" fill={CHART.soft}>
            playback speed (log scale)
          </text>
          <text transform={`translate(13 ${(margin.top + plotBottom) / 2}) rotate(-90)`} textAnchor="middle" fontSize="12.5" fill={CHART.soft}>
            {yLabel}
          </text>

          {active !== null && (
            <line x1={x(speeds[active])} x2={x(speeds[active])} y1={margin.top} y2={plotBottom} stroke={CHART.ink} strokeWidth="1" />
          )}

          {engines.map((e) => (
            <g key={e}>
              <path d={path(series[e])} fill="none" stroke={engineColor(e)} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
              {series[e].map((v, i) =>
                v === null ? null : (
                  <Marker key={i} engine={e} x={x(speeds[i])} y={y(v)} r={active === i ? 6.5 : 4.8} />
                ),
              )}
            </g>
          ))}

          {showEndLabels &&
            ends.map((d) => (
              <text
                key={d.engine}
                x={x(speeds[lastIndex]) + 14}
                y={y(d.v)}
                dy="0.34em"
                fontSize="13"
                fontWeight="600"
                fill={CHART.ink}
              >
                {ENGINES[d.engine].name}
              </text>
            ))}
        </svg>
      )}
      <ChartTooltip tip={tip} width={width} />
    </div>
  );
}
