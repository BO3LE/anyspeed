import { mixHex } from "@/components/charts/kit";
import { formatPitch, formatSpeed, formatSpeedTick, isResampled } from "../speeds";
import type { EngineKey, EvalMatrix2D, MatrixCell, Metric2D, RateMetric } from "./types";

const key = (len: number, speed: number, pitch: number) => `${len}|${speed}|${pitch}`;

export type CellIndex = Map<string, MatrixCell>;

export function buildIndex(data: EvalMatrix2D): CellIndex {
  return new Map(data.cells.map((c) => [key(c.clip_len_s, c.speed, c.pitch_st), c]));
}

export function cellAt(index: CellIndex, len: number, speed: number, pitch: number): MatrixCell | null {
  return index.get(key(len, speed, pitch)) ?? null;
}

const num = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

/** Accepts only well-formed matrices; anything else is treated as "not generated". */
export function parseMatrix(json: unknown): EvalMatrix2D | null {
  const d = json as Partial<EvalMatrix2D> | null;
  if (!d || !Array.isArray(d.clip_lengths) || !Array.isArray(d.speeds) || !Array.isArray(d.pitch_semitones) || !Array.isArray(d.cells)) return null;
  if (!d.clip_lengths.every(num) || !d.speeds.every(num) || !d.pitch_semitones.every(num) || d.clip_lengths.length === 0) return null;
  const cells = d.cells.filter(
    (c): c is MatrixCell =>
      !!c && num(c.speed) && num(c.pitch_st) && num(c.clip_len_s) && num(c.classic?.top1_hit_rate) && num(c.peaknetfp?.top1_hit_rate),
  );
  if (cells.length === 0) return null;
  return { ...(d as EvalMatrix2D), cells };
}

export function isRate(metric: Metric2D): metric is RateMetric {
  return metric === "hit" || metric === "found" || metric === "plain";
}

/** True when the file says what the plain network does on its own (written since the pitch search exists). */
export function hasPlain(data: EvalMatrix2D): boolean {
  return data.cells.some((c) => num(c.peaknetfp.plain_top1_hit_rate));
}

export function valueOf(cell: MatrixCell | null, engine: EngineKey, metric: Metric2D): number | null {
  if (!cell) return null;
  switch (metric) {
    case "hit":
      return cell[engine].top1_hit_rate;
    case "found":
      return num(cell[engine].found_rate) ? (cell[engine].found_rate as number) : null;
    case "plain": // Classic has no pitch search: its plain result is its result
      return engine === "peaknetfp" ? (num(cell.peaknetfp.plain_top1_hit_rate) ? cell.peaknetfp.plain_top1_hit_rate : null) : cell.classic.top1_hit_rate;
    case "speed_mae":
      return engine === "peaknetfp" && num(cell.peaknetfp.speed_mae) ? cell.peaknetfp.speed_mae : null;
    case "pitch_mae":
      return engine === "peaknetfp" && num(cell.peaknetfp.pitch_mae_st) ? cell.peaknetfp.pitch_mae_st : null;
    case "delta":
      return cell.peaknetfp.top1_hit_rate - cell.classic.top1_hit_rate;
  }
}

/** Upper end of the colour scale: 1 for rates, the largest value present for errors. */
export function scaleMax(data: EvalMatrix2D, len: number, metric: Metric2D): number {
  if (isRate(metric) || metric === "delta") return 1;
  let max = 0;
  for (const c of data.cells) {
    if (c.clip_len_s !== len) continue;
    const v = valueOf(c, "peaknetfp", metric);
    if (v !== null && v > max) max = v;
  }
  return max > 0 ? max : 1;
}

const WHITE = "#FFFFFF";
const SCALE = {
  classic: { mid: "#F9D8E6", end: "#E05A94" },
  peaknetfp: { mid: "#D6EBF2", end: "#7ED957" },
} as const;

/** White → engine tint (50 %) → engine colour (100 %). */
export function heatColor(engine: EngineKey, t: number): string {
  const { mid, end } = SCALE[engine];
  const c = Math.min(1, Math.max(0, t));
  return c <= 0.5 ? mixHex(WHITE, mid, c / 0.5) : mixHex(mid, end, (c - 0.5) / 0.5);
}

/** Errors: more error = darker, in PeakNetFP's blue-to-green scale. */
export function errorColor(v: number, max: number): string {
  return heatColor("peaknetfp", v / max);
}

/** Difference of hit rates: PeakNetFP ahead → green, Classic ahead → pink, level → white. */
export function deltaColor(v: number): string {
  const c = Math.max(-1, Math.min(1, v));
  return c >= 0 ? mixHex(WHITE, SCALE.peaknetfp.end, c) : mixHex(WHITE, SCALE.classic.end, -c);
}

export function cellColor(data: EvalMatrix2D, len: number, metric: Metric2D, engine: EngineKey, v: number | null): string {
  if (v === null) return "#F3F3F3";
  if (metric === "delta") return deltaColor(v);
  if (isRate(metric)) return heatColor(engine, v);
  return errorColor(v, scaleMax(data, len, metric));
}

export function formatRate(v: number): string {
  return `${(v * 100).toFixed(1)}%`;
}

/** Text inside a heatmap cell (kept short: cells are ~40 px wide on a phone). */
export function formatCellValue(metric: Metric2D, v: number): string {
  switch (metric) {
    case "hit":
    case "found":
    case "plain":
      return v >= 1 ? "100" : v <= 0 ? "0" : (v * 100).toFixed(0);
    case "delta": {
      const pp = Math.round(v * 100);
      return pp > 0 ? `+${pp}` : `${pp}`;
    }
    case "speed_mae":
      return v < 0.1 ? v.toFixed(3).replace(/^0/, "") : v.toFixed(2);
    case "pitch_mae":
      return v.toFixed(2).replace(/^0/, "");
  }
}

export const METRIC_LABEL: Record<Metric2D, string> = {
  hit: "Top-1 Hit Rate (%)",
  found: "Found Rate (%)",
  plain: "Top-1 Without Pitch Search (%)",
  speed_mae: "Speed MAE (×)",
  pitch_mae: "Pitch MAE (st)",
  delta: "Delta (PeakNetFP − Classic)",
};

/** Contiguous pitch range around 0 st, at one speed, where the rate stays at or above `floor`. */
export function pitchTolerance(
  data: EvalMatrix2D,
  index: CellIndex,
  len: number,
  engine: EngineKey,
  speed = 1,
  floor = 0.8,
  metric: RateMetric = "hit",
): [number, number] | null {
  const pitches = [...data.pitch_semitones].sort((a, b) => a - b);
  const ok = (p: number) => {
    const v = valueOf(cellAt(index, len, speed, p), engine, metric);
    return v !== null && v >= floor;
  };
  const i0 = pitches.indexOf(0);
  if (i0 < 0 || !ok(0)) return null;
  let lo = i0;
  let hi = i0;
  while (lo > 0 && ok(pitches[lo - 1])) lo--;
  while (hi < pitches.length - 1 && ok(pitches[hi + 1])) hi++;
  return [pitches[lo], pitches[hi]];
}

/** Mean hit rate over the resampled diagonal (pitch ≈ 12·log2 speed) of one clip length. */
export function resampledAverage(data: EvalMatrix2D, len: number, engine: EngineKey): { mean: number; cells: number } | null {
  const hits = data.cells.filter((c) => c.clip_len_s === len && c.is_resampled).map((c) => c[engine].top1_hit_rate);
  return hits.length ? { mean: hits.reduce((a, b) => a + b, 0) / hits.length, cells: hits.length } : null;
}

/** Mean pitch error of PeakNetFP over every cell of one clip length that has one. */
export function overallPitchMae(data: EvalMatrix2D, len: number): { mean: number; cells: number } | null {
  const v = data.cells.filter((c) => c.clip_len_s === len).map((c) => c.peaknetfp.pitch_mae_st).filter(num);
  return v.length ? { mean: v.reduce((a, b) => a + b, 0) / v.length, cells: v.length } : null;
}

/** One-line description of a cell, in the page's own words. */
export function describeCell(cell: MatrixCell): string {
  const { classic, peaknetfp: p } = cell;
  const parts = [
    `At ${formatSpeedTick(cell.speed)} speed & ${formatPitch(cell.pitch_st)} (${cell.clip_len_s}s clip): Classic ${formatRate(classic.top1_hit_rate)} vs. PeakNetFP ${formatRate(p.top1_hit_rate)}`,
  ];
  if (num(p.speed_est_mean)) parts.push(`Est. Speed ${formatSpeed(p.speed_est_mean)}`);
  if (num(p.pitch_est_mean_st)) parts.push(`Est. Pitch ${formatPitch(p.pitch_est_mean_st)}`);
  return parts.join(" · ");
}

export { isResampled };
