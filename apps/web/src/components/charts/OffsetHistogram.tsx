"use client";

import { scaleLinear } from "d3-scale";
import { useState } from "react";
import { CHART, ChartTooltip, niceTicks, useElementWidth, type TooltipState } from "./kit";

/**
 * Classic engine's offset histogram: for every matching hash, song time minus
 * clip time. A real match at 1× piles into one tall bin; the bin height is the
 * score, compared against the threshold line.
 */
export function OffsetHistogram({
  histogram,
  threshold,
  height = 220,
  ariaLabel,
}: {
  histogram: { bin_s: number; offsets_s: number[]; counts: number[] };
  threshold: number;
  height?: number;
  ariaLabel: string;
}) {
  const [ref, width] = useElementWidth();
  const [tip, setTip] = useState<(TooltipState & { index: number }) | null>(null);
  const { offsets_s: offsets, counts, bin_s: bin } = histogram;
  // Room for the widest count on the axis (scores can run into the thousands).
  const widest = String(Math.max(threshold, ...counts, 0)).length;
  const margin = { top: 22, right: 14, bottom: 40, left: 30 + widest * 7 + 10 };
  const n = Math.min(offsets.length, counts.length);

  let maxCount = 0;
  let maxIndex = -1;
  for (let i = 0; i < n; i++) {
    if (counts[i] > maxCount) {
      maxCount = counts[i];
      maxIndex = i;
    }
  }
  const lo = n ? offsets[0] : 0;
  const hi = n ? offsets[n - 1] + bin : 1;
  const yMax = Math.max(maxCount, threshold) * 1.15 || 1;
  const x = scaleLinear().domain([lo, hi]).range([margin.left, Math.max(margin.left + 10, width - margin.right)]);
  const y = scaleLinear().domain([0, yMax]).range([height - margin.bottom, margin.top]);
  const plotBottom = height - margin.bottom;
  const barW = Math.max(1, Math.min(24, x(lo + bin) - x(lo) - (x(lo + bin) - x(lo) > 4 ? 2 : 0)));
  const yTicks = niceTicks(0, yMax, 4).filter((t) => Number.isInteger(t));
  const xTicks = x.ticks(width < 380 ? 4 : 7);
  const passed = maxCount >= threshold;

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!n) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const v = x.invert(e.clientX - rect.left);
    const i = Math.min(n - 1, Math.max(0, Math.floor((v - lo) / bin)));
    setTip({
      index: i,
      x: x(offsets[i] + bin / 2),
      y: y(counts[i]),
      content: (
        <div className="num text-xs leading-relaxed">
          <div>
            <strong>{counts[i]}</strong> aligned {counts[i] === 1 ? "hash" : "hashes"}
          </div>
          <div>
            offset {offsets[i].toFixed(1)}–{(offsets[i] + bin).toFixed(1)} s
          </div>
        </div>
      ),
    });
  };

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
          {yTicks.map((t) => (
            <g key={t}>
              <line x1={margin.left} x2={width - margin.right} y1={y(t)} y2={y(t)} stroke={CHART.grid} />
              <text x={margin.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize="11" fill={CHART.muted} fontFamily={CHART.font}>
                {t}
              </text>
            </g>
          ))}
          {xTicks.map((t) => (
            <text key={t} x={x(t)} y={plotBottom + 16} textAnchor="middle" fontSize="11" fill={CHART.muted} fontFamily={CHART.font}>
              {t}
            </text>
          ))}
          <text x={(margin.left + width - margin.right) / 2} y={height - 6} textAnchor="middle" fontSize="12" fill={CHART.soft}>
            song time − clip time (s)
          </text>
          <text transform={`translate(12 ${(margin.top + plotBottom) / 2}) rotate(-90)`} textAnchor="middle" fontSize="12" fill={CHART.soft}>
            aligned hashes
          </text>

          {Array.from({ length: n }, (_, i) => {
            if (counts[i] <= 0) return null;
            const h = plotBottom - y(counts[i]);
            const cx = x(offsets[i] + bin / 2);
            const isMax = i === maxIndex;
            const r = Math.min(4, barW / 2, h);
            const left = cx - barW / 2;
            const top = y(counts[i]);
            return (
              <path
                key={i}
                d={`M${left} ${plotBottom} V${top + r} Q${left} ${top} ${left + r} ${top} H${left + barW - r} Q${left + barW} ${top} ${left + barW} ${top + r} V${plotBottom} Z`}
                fill={isMax && passed ? CHART.classic : "#F7A8C8"}
                opacity={tip && tip.index !== i ? 0.6 : 1}
              />
            );
          })}
          <line x1={margin.left} x2={width - margin.right} y1={plotBottom} y2={plotBottom} stroke={CHART.axis} />

          {/* Threshold: a real threshold, so a dashed rule is the right mark. */}
          <line x1={margin.left} x2={width - margin.right} y1={y(threshold)} y2={y(threshold)} stroke={CHART.ink} strokeWidth="1.5" strokeDasharray="6 5" />
          <text x={width - margin.right} y={y(threshold) - 6} textAnchor="end" fontSize="11" fill={CHART.ink} fontFamily={CHART.font}>
            threshold {threshold}
          </text>
          {maxIndex >= 0 && passed && (
            <text
              x={Math.min(width - margin.right - 4, Math.max(margin.left + 4, x(offsets[maxIndex] + bin / 2)))}
              y={y(maxCount) - 7}
              textAnchor={x(offsets[maxIndex]) > width * 0.7 ? "end" : x(offsets[maxIndex]) < width * 0.3 ? "start" : "middle"}
              fontSize="12"
              fontWeight="600"
              fill={CHART.ink}
              fontFamily={CHART.font}
            >
              {maxCount}
            </text>
          )}
          {n === 0 && (
            <text x={(margin.left + width - margin.right) / 2} y={(margin.top + plotBottom) / 2} textAnchor="middle" fontSize="13" fill={CHART.muted}>
              no matching hashes
            </text>
          )}
        </svg>
      )}
      <ChartTooltip tip={tip} width={width} />
    </div>
  );
}
