"use client";

import { scaleLinear, scaleLog } from "d3-scale";
import { line as d3line } from "d3-shape";
import { useState } from "react";
import type { EvalMatrix } from "@/lib/api/types";
import { formatSpeedTick } from "@/lib/speeds";
import { CHART, ChartTooltip, Marker, niceTicks, useElementWidth } from "../charts/kit";

/**
 * PeakNetFP's speed-estimate error (mean absolute error, in ×) against the
 * true speed. The selected clip length is drawn in the engine colour; the
 * other lengths stay grey for context.
 */
export function SpeedErrorChart({
  speeds,
  lengths,
  mae,
  selectedLength,
  height = 320,
}: {
  speeds: number[];
  lengths: number[];
  mae: EvalMatrix;
  selectedLength: number;
  height?: number;
}) {
  const [ref, width] = useElementWidth();
  const [active, setActive] = useState<number | null>(null);
  const wide = width >= 560;
  const margin = { top: 24, right: wide ? 64 : 16, bottom: 46, left: 58 };
  const plotBottom = height - margin.bottom;

  const rows = lengths
    .map((len, li) => ({ len, li, values: mae[li] ?? [] }))
    .filter((r) => r.values.some((v) => v !== null && v !== undefined));
  let maxV = 0;
  for (const r of rows) for (const v of r.values) if (v !== null && v > maxV) maxV = v;
  const yMax = maxV > 0 ? maxV * 1.15 : 0.05;

  const x = scaleLog()
    .domain([speeds[0], speeds[speeds.length - 1]])
    .range([margin.left + 12, Math.max(margin.left + 30, width - margin.right - 12)]);
  const y = scaleLinear().domain([0, yMax]).range([plotBottom, margin.top]);
  const yTicks = niceTicks(0, yMax, 4);
  const labels = speeds.filter((s) =>
    (wide ? [0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.4, 1.6, 1.8, 2] : [0.5, 0.7, 1, 1.4, 2]).some((w) => Math.abs(w - s) < 1e-6),
  );
  const path = (values: (number | null)[]) =>
    d3line<number | null>()
      .defined((v) => v !== null && v !== undefined)
      .x((_, i) => x(speeds[i]))
      .y((v) => y(v ?? 0))(values) ?? "";

  const selected = rows.find((r) => r.li === selectedLength) ?? null;
  const others = rows.filter((r) => r.li !== selectedLength);
  const last = speeds.length - 1;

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

  const tip =
    active !== null
      ? {
          x: x(speeds[active]),
          y: margin.top + 4,
          content: (
            <div className="grid gap-0.5">
              <div className="num text-xs text-ink-soft">true speed {formatSpeedTick(speeds[active])}</div>
              {rows.map((r) => {
                const v = r.values[active];
                return (
                  <div key={r.li} className={`num text-sm ${r.li === selectedLength ? "font-semibold" : "text-ink-soft"}`}>
                    {r.len} s clip: {v === null || v === undefined ? "n/a" : `±${v.toFixed(3)}×`}
                  </div>
                );
              })}
            </div>
          ),
        }
      : null;

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowRight") setActive((i) => Math.min(last, (i ?? -1) + 1));
    else if (e.key === "ArrowLeft") setActive((i) => Math.max(0, (i ?? speeds.length) - 1));
    else if (e.key === "Escape") setActive(null);
    else return;
    e.preventDefault();
  };

  const ariaLabel = `Mean absolute error of PeakNetFP's speed estimate against true speed, one line per clip length.`;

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
                {t === 0 ? "0" : `±${Number(t.toFixed(3))}×`}
              </text>
            </g>
          ))}
          <line x1={x(1)} x2={x(1)} y1={margin.top - 4} y2={plotBottom} stroke={CHART.axis} />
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
            true playback speed (log scale)
          </text>

          {active !== null && (
            <line x1={x(speeds[active])} x2={x(speeds[active])} y1={margin.top} y2={plotBottom} stroke={CHART.ink} />
          )}

          {others.map((r) => (
            <g key={r.li}>
              <path d={path(r.values)} fill="none" stroke="#A9AAB4" strokeWidth="2" strokeLinejoin="round" />
              {wide && r.values[last] !== null && r.values[last] !== undefined && (
                <text x={x(speeds[last]) + 12} y={y(r.values[last] as number)} dy="0.34em" fontSize="12" fill={CHART.muted} fontFamily={CHART.font}>
                  {r.len} s
                </text>
              )}
            </g>
          ))}
          {selected && (
            <g>
              <path d={path(selected.values)} fill="none" stroke={CHART.peaknet} strokeWidth="2.5" strokeLinejoin="round" />
              {selected.values.map((v, i) =>
                v === null || v === undefined ? null : (
                  <Marker key={i} engine="peaknet" x={x(speeds[i])} y={y(v)} r={active === i ? 6.5 : 4.8} />
                ),
              )}
              {wide && selected.values[last] !== null && selected.values[last] !== undefined && (
                <text x={x(speeds[last]) + 12} y={y(selected.values[last] as number)} dy="0.34em" fontSize="13" fontWeight="600" fill={CHART.ink} fontFamily={CHART.font}>
                  {selected.len} s
                </text>
              )}
            </g>
          )}
          {rows.length === 0 && (
            <text x={(margin.left + width - margin.right) / 2} y={(margin.top + plotBottom) / 2} textAnchor="middle" fontSize="13" fill={CHART.muted}>
              no speed-estimate data in this evaluation
            </text>
          )}
        </svg>
      )}
      <ChartTooltip tip={tip} width={width} />
    </div>
  );
}
