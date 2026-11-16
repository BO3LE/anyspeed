"use client";

import { scaleLinear } from "d3-scale";
import { useMemo } from "react";
import type { EngineName } from "@/lib/api/types";
import { CHART, engineColor, useElementWidth } from "./kit";

type Peak = readonly [number, number, number?];

/**
 * Constellation map: the clip's spectral peaks as stars (time → right,
 * frequency → up). Both engines start from this picture.
 *  - Classic overlay: lines sketching how nearby peaks are paired into hashes.
 *  - PeakNetFP overlay: the overlapping 1 s segments (0.5 s hop) it embeds.
 */
export function Constellation({
  engine,
  peaks,
  duration,
  height = 230,
  ariaLabel,
}: {
  engine: EngineName;
  peaks: readonly Peak[];
  duration: number;
  height?: number;
  ariaLabel: string;
}) {
  const [ref, width] = useElementWidth();
  const margin = { top: engine === "peaknet" ? 26 : 14, right: 12, bottom: 34, left: 40 };
  const color = engineColor(engine);

  const maxF = useMemo(() => {
    let m = 4000;
    for (const p of peaks) if (p[1] > m) m = p[1];
    return Math.ceil(m / 1000) * 1000;
  }, [peaks]);

  // Amplitudes are shown relative to this clip (its quietest peak → faint, its loudest → bright),
  // so the picture reads the same whatever absolute range the engine reports.
  const ampRange = useMemo(() => {
    let lo = Infinity;
    let hi = -Infinity;
    for (const p of peaks) {
      if (p[2] === undefined) continue;
      if (p[2] < lo) lo = p[2];
      if (p[2] > hi) hi = p[2];
    }
    return Number.isFinite(lo) && hi > lo ? { lo, span: hi - lo } : null;
  }, [peaks]);

  const x = scaleLinear().domain([0, Math.max(1, duration)]).range([margin.left, Math.max(margin.left + 10, width - margin.right)]);
  const y = scaleLinear().domain([0, maxF]).range([height - margin.bottom, margin.top]);

  // Illustrative hash pairs: each anchor peak linked to a few peaks that follow it.
  const pairs = useMemo(() => {
    if (engine !== "classic") return [];
    const out: [number, number][] = [];
    const stride = Math.max(1, Math.floor(peaks.length / 28));
    for (let i = 0; i < peaks.length && out.length < 70; i += stride) {
      let linked = 0;
      for (let j = i + 1; j < peaks.length && linked < 3; j++) {
        const dt = peaks[j][0] - peaks[i][0];
        if (dt > 1.2) break;
        if (dt > 0.08 && Math.abs(peaks[j][1] - peaks[i][1]) < 1400) {
          out.push([i, j]);
          linked++;
        }
      }
    }
    return out;
  }, [engine, peaks]);

  const segments = useMemo(() => {
    if (engine !== "peaknet") return [];
    const out: number[] = [];
    for (let s = 0; s + 1 <= duration + 1e-6 && out.length < 80; s += 0.5) out.push(s);
    return out;
  }, [engine, duration]);

  const xTicks = x.ticks(width < 380 ? 4 : 6);
  const yTicks = [0, maxF / 4, maxF / 2, (maxF * 3) / 4, maxF];

  return (
    <div ref={ref} className="relative w-full overflow-hidden rounded-2xl bg-ink" style={{ height }}>
      {width > 0 && (
        <svg width={width} height={height} role="img" aria-label={ariaLabel} className="absolute left-0 top-0">
          {yTicks.map((t) => (
            <g key={t}>
              <line x1={margin.left} x2={width - margin.right} y1={y(t)} y2={y(t)} stroke="#FFFFFF" strokeOpacity="0.08" />
              <text x={margin.left - 7} y={y(t)} dy="0.32em" textAnchor="end" fontSize="10.5" fill="#FFFFFF" fillOpacity="0.6" fontFamily={CHART.font}>
                {t / 1000}
              </text>
            </g>
          ))}
          {xTicks.map((t) => (
            <text key={t} x={x(t)} y={height - margin.bottom + 15} textAnchor="middle" fontSize="10.5" fill="#FFFFFF" fillOpacity="0.6" fontFamily={CHART.font}>
              {t}
            </text>
          ))}
          <text x={(margin.left + width - margin.right) / 2} y={height - 5} textAnchor="middle" fontSize="11" fill="#FFFFFF" fillOpacity="0.7">
            time (s)
          </text>
          <text transform={`translate(11 ${(margin.top + height - margin.bottom) / 2}) rotate(-90)`} textAnchor="middle" fontSize="11" fill="#FFFFFF" fillOpacity="0.7">
            frequency (kHz)
          </text>

          {segments.map((s, i) => (
            <line
              key={s}
              x1={x(s) + 1.5}
              x2={x(Math.min(duration, s + 1)) - 1.5}
              y1={i % 2 === 0 ? 9 : 16}
              y2={i % 2 === 0 ? 9 : 16}
              stroke={color}
              strokeWidth="3"
              strokeLinecap="round"
              opacity="0.9"
            />
          ))}

          {pairs.map(([a, b], i) => (
            <line
              key={i}
              x1={x(peaks[a][0])}
              y1={y(peaks[a][1])}
              x2={x(peaks[b][0])}
              y2={y(peaks[b][1])}
              stroke={color}
              strokeWidth="1"
              opacity="0.7"
            />
          ))}

          {peaks.map((p, i) => {
            const amp = p[2] !== undefined && ampRange ? (p[2] - ampRange.lo) / ampRange.span : 0.55;
            return (
              <circle
                key={i}
                cx={x(p[0])}
                cy={y(p[1])}
                r={1 + amp * 1.9}
                fill={amp > 0.85 ? "#B9FF66" : "#FFFFFF"}
                opacity={0.4 + amp * 0.6}
              />
            );
          })}
          {peaks.length === 0 && (
            <text x={width / 2} y={height / 2} textAnchor="middle" fontSize="13" fill="#FFFFFF" fillOpacity="0.7">
              no peaks returned
            </text>
          )}
        </svg>
      )}
    </div>
  );
}
