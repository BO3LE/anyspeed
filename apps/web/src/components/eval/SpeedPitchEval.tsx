"use client";

import { useMemo, useState } from "react";
import useSWR from "swr";
import type { EngineName } from "@/lib/api/types";
import { buildIndex, cellAt, cellColor, describeCell, formatCellValue, formatRate, METRIC_LABEL, overallPitchMae, parseMatrix, pitchTolerance, resampledAverage, valueOf, type CellIndex } from "@/lib/eval2d/logic";
import type { EngineKey, EvalMatrix2D, MatrixCell, Metric2D } from "@/lib/eval2d/types";
import { formatDateTime } from "@/lib/format";
import { formatPitch, formatPitchTick, formatSpeed, formatSpeedTick } from "@/lib/speeds";
import { engineColor } from "../charts/kit";
import { EngineLabel } from "../ui/EngineGlyph";
import { SectionHeading } from "../ui/PageHeader";
import { EmptyState, ErrorState, LoadingBlock } from "../ui/States";
import { Segmented } from "./EvalDashboard";

const MATRIX_URL = "/data/evaluation_matrix.json";
const INK = "#191A23";

async function fetchMatrix(): Promise<EvalMatrix2D | null> {
  const res = await fetch(MATRIX_URL, { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`Could not load ${MATRIX_URL} (${res.status})`);
  return parseMatrix(await res.json());
}

const engineName = (e: EngineKey): EngineName => (e === "classic" ? "classic" : "peaknet");
type Coord = { speed: number; pitch: number };

function Heatmap({
  engine,
  data,
  index,
  len,
  metric,
  diagonal,
  active,
  onHover,
  onPin,
}: {
  engine: EngineKey;
  data: EvalMatrix2D;
  index: CellIndex;
  len: number;
  metric: Metric2D;
  diagonal: boolean;
  active: Coord | null;
  onHover: (c: Coord | null) => void;
  onPin: (c: Coord) => void;
}) {
  const pitches = useMemo(() => [...data.pitch_semitones].sort((a, b) => b - a), [data.pitch_semitones]);
  const speeds = useMemo(() => [...data.speeds].sort((a, b) => a - b), [data.speeds]);
  const noData = metric !== "hit" && metric !== "delta" && engine === "classic";

  return (
    <div className="min-w-0">
      <p className="mb-2 flex flex-wrap items-baseline gap-x-2 text-lg font-semibold">
        {metric === "delta" ? (
          <span>PeakNetFP − Classic</span>
        ) : (
          <EngineLabel engine={engineName(engine)} size={17} />
        )}
        <span className="text-sm font-normal text-ink-soft">
          {METRIC_LABEL[metric]} · {len} s clip
        </span>
      </p>
      <div className="relative">
        <table className="w-full table-fixed border-collapse" aria-label={`${engine === "classic" ? "Classic" : "PeakNetFP"} ${METRIC_LABEL[metric]} by speed and pitch`}>
          <thead>
            <tr>
              <th scope="col" className="w-9 p-0.5 text-right text-[0.65rem] font-normal text-ink-soft sm:w-11">
                st \ ×
              </th>
              {speeds.map((s) => (
                <th key={s} scope="col" className="num p-0.5 text-center text-[0.7rem] font-medium sm:text-xs">
                  {formatSpeedTick(s)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {pitches.map((p) => (
              <tr key={p}>
                <th scope="row" className={`num p-0.5 pr-1.5 text-right text-xs ${p === 0 ? "font-bold" : "font-normal text-ink-soft"}`}>
                  {formatPitchTick(p)}
                </th>
                {speeds.map((s) => {
                  const cell = cellAt(index, len, s, p);
                  const v = noData ? null : valueOf(cell, engine, metric);
                  const isActive = active !== null && active.speed === s && active.pitch === p;
                  const onDiagonal = diagonal && !!cell?.is_resampled;
                  return (
                    <td key={s} className="border border-paper p-0">
                      <button
                        type="button"
                        disabled={!cell}
                        onMouseEnter={() => onHover({ speed: s, pitch: p })}
                        onMouseLeave={() => onHover(null)}
                        onFocus={() => onHover({ speed: s, pitch: p })}
                        onBlur={() => onHover(null)}
                        onClick={() => onPin({ speed: s, pitch: p })}
                        aria-label={`${formatSpeedTick(s)}, ${formatPitch(p)}: ${v === null ? "no value" : metric === "hit" ? formatRate(v) : formatCellValue(metric, v)}${onDiagonal ? ", resampled diagonal" : ""}`}
                        className="num relative block h-7 w-full text-center text-[0.68rem] leading-7 sm:h-8 sm:text-[0.78rem] sm:leading-8"
                        style={{
                          background: cellColor(data, len, metric, engine, v),
                          color: INK,
                          fontWeight: p === 0 ? 700 : 400,
                          boxShadow: isActive ? `inset 0 0 0 3px ${INK}` : onDiagonal ? `inset 0 0 0 2px ${INK}` : undefined,
                          cursor: cell ? "pointer" : "default",
                        }}
                      >
                        {v === null ? "–" : formatCellValue(metric, v)}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-1.5 flex justify-between text-xs text-ink-soft">
        <span>pitch ↑ (st)</span>
        <span>playback speed →</span>
      </p>
      {noData && <p className="mt-2 text-sm text-ink-soft">Classic reports neither a speed nor a pitch, so there is no error to show.</p>}
    </div>
  );
}

function DetailCard({ cell, coord }: { cell: MatrixCell | null; coord: Coord | null }) {
  if (!coord || !cell) {
    return (
      <div className="card-flat bg-mist p-4 text-ink-soft" aria-live="polite">
        Hover or tap any cell: both maps highlight it and the exact numbers appear here.
      </div>
    );
  }
  const p = cell.peaknetfp;
  const delta = p.top1_hit_rate - cell.classic.top1_hit_rate;
  const stat = (label: string, value: string) => (
    <div className="rounded-xl bg-mist px-3 py-2">
      <dt className="text-xs text-ink-soft">{label}</dt>
      <dd className="num text-base font-semibold">{value}</dd>
    </div>
  );
  return (
    <div className="card-flat p-4" aria-live="polite" data-testid="cell-detail">
      <p className="text-lg font-semibold leading-snug">{describeCell(cell)}</p>
      <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {stat("Delta", `${delta >= 0 ? "+" : ""}${(delta * 100).toFixed(1)} pp`)}
        {stat("Speed MAE", typeof p.speed_mae === "number" ? `${p.speed_mae.toFixed(3)}×` : "n/a")}
        {stat("Pitch MAE", typeof p.pitch_mae_st === "number" ? `${p.pitch_mae_st.toFixed(2)} st` : "n/a")}
        {stat(
          "Latency C / P",
          `${typeof cell.classic.mean_latency_ms === "number" ? cell.classic.mean_latency_ms.toFixed(0) : "–"} / ${typeof p.mean_latency_ms === "number" ? p.mean_latency_ms.toFixed(0) : "–"} ms`,
        )}
      </dl>
      {cell.is_resampled && (
        <p className="mt-2 text-sm text-ink-soft">
          On the resampled diagonal: {formatPitch(cell.pitch_st)} is what a record or tape gives at {formatSpeed(cell.speed)} (Nightcore / Slowed + Reverb).
        </p>
      )}
    </div>
  );
}

function Slice({
  title,
  xLabel,
  xs,
  xFormat,
  series,
  highlightX,
}: {
  title: string;
  xLabel: string;
  xs: number[];
  xFormat: (x: number) => string;
  series: { engine: EngineKey; ys: (number | null)[] }[];
  highlightX?: number;
}) {
  const W = 360;
  const H = 190;
  const m = { l: 38, r: 12, t: 10, b: 36 };
  const x = (i: number) => m.l + (xs.length === 1 ? 0.5 : i / (xs.length - 1)) * (W - m.l - m.r);
  const y = (v: number) => m.t + (1 - v) * (H - m.t - m.b);
  const summary = series
    .map((s) => `${s.engine === "classic" ? "Classic" : "PeakNetFP"}: ${xs.map((xv, i) => `${xFormat(xv)} ${s.ys[i] === null ? "n/a" : formatRate(s.ys[i] as number)}`).join(", ")}`)
    .join(". ");
  return (
    <div className="card-flat p-4">
      <p className="font-semibold">{title}</p>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full" role="img" aria-label={`${title}. ${summary}`}>
        {[0, 0.5, 1].map((t) => (
          <g key={t}>
            <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} stroke="#DCDCE1" />
            <text x={m.l - 6} y={y(t)} dy="0.35em" textAnchor="end" fontSize="10" fill="#4B4C57">
              {t * 100}%
            </text>
          </g>
        ))}
        {xs.map((xv, i) => (
          <text key={xv} x={x(i)} y={H - 16} textAnchor="middle" fontSize="10" fontWeight={xv === highlightX ? 700 : 400} fill="#4B4C57">
            {xFormat(xv)}
          </text>
        ))}
        <text x={(m.l + W - m.r) / 2} y={H - 3} textAnchor="middle" fontSize="10" fill="#4B4C57">
          {xLabel}
        </text>
        {series.map((s) => {
          const color = engineColor(engineName(s.engine));
          const pts = s.ys.map((v, i) => (v === null ? null : ([x(i), y(v)] as const)));
          const path = pts.filter((p): p is readonly [number, number] => p !== null).map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ");
          return (
            <g key={s.engine}>
              <path d={path} fill="none" stroke={color} strokeWidth="2.5" strokeLinejoin="round" />
              {pts.map((p, i) => p && <circle key={i} cx={p[0]} cy={p[1]} r="3.5" fill={color} stroke={INK} strokeWidth="1" />)}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function Callout({ title, big, sub }: { title: string; big: string; sub: React.ReactNode }) {
  return (
    <div className="card p-5">
      <p className="eyebrow text-ink-soft">{title}</p>
      <p className="mt-1 text-4xl font-semibold tracking-tight">{big}</p>
      <div className="mt-2 text-sm text-ink-soft">{sub}</div>
    </div>
  );
}

function range([lo, hi]: [number, number]): string {
  return lo === hi ? formatPitch(lo) : `${formatPitch(lo)} to ${formatPitch(hi)}`;
}

function Loaded({ data }: { data: EvalMatrix2D }) {
  const index = useMemo(() => buildIndex(data), [data]);
  const lengths = useMemo(() => [...data.clip_lengths].sort((a, b) => a - b), [data.clip_lengths]);
  const [len, setLen] = useState(lengths.includes(10) ? 10 : lengths[Math.floor(lengths.length / 2)]);
  const [metric, setMetric] = useState<Metric2D>("hit");
  const [diagonal, setDiagonal] = useState(false);
  const [hover, setHover] = useState<Coord | null>(null);
  const [pinned, setPinned] = useState<Coord | null>(null);
  const active = hover ?? pinned;
  const activeCell = active ? cellAt(index, len, active.speed, active.pitch) : null;

  const speedsSorted = useMemo(() => [...data.speeds].sort((a, b) => a - b), [data.speeds]);
  const pitchesSorted = useMemo(() => [...data.pitch_semitones].sort((a, b) => a - b), [data.pitch_semitones]);
  const sliceAt = (speed: number | null, pitch: number | null): { classic: (number | null)[]; peaknetfp: (number | null)[] } => {
    const xs = speed !== null ? pitchesSorted : speedsSorted;
    const get = (e: EngineKey) => xs.map((xv) => cellAt(index, len, speed ?? xv, pitch ?? xv)?.[e].top1_hit_rate ?? null);
    return { classic: get("classic"), peaknetfp: get("peaknetfp") };
  };
  const hasSlice1 = speedsSorted.includes(1);
  const hasSlice2 = pitchesSorted.includes(2);
  const s1 = sliceAt(1, null);
  const s2 = sliceAt(null, 2);

  const tolP = pitchTolerance(data, index, len, "peaknetfp");
  const tolC = pitchTolerance(data, index, len, "classic");
  const diagP = resampledAverage(data, len, "peaknetfp");
  const diagC = resampledAverage(data, len, "classic");
  const mae = overallPitchMae(data, len);

  const maps: EngineKey[] = metric === "delta" ? ["peaknetfp"] : ["classic", "peaknetfp"];

  return (
    <div className="grid gap-8">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <Segmented label="Clip length" options={lengths.map((n) => ({ value: n, label: `${n}s` }))} value={len} onChange={setLen} />
        <Segmented
          label="Metric"
          options={(["hit", "speed_mae", "pitch_mae", "delta"] as Metric2D[]).map((m) => ({ value: m, label: METRIC_LABEL[m] }))}
          value={metric}
          onChange={setMetric}
        />
        <button
          type="button"
          role="switch"
          aria-checked={diagonal}
          onClick={() => setDiagonal((d) => !d)}
          className={`inline-flex items-center gap-2.5 rounded-full border border-ink px-4 py-2 text-sm font-medium transition-colors ${diagonal ? "bg-lime" : "bg-paper hover:bg-mist"}`}
        >
          <span aria-hidden className={`grid size-4 place-items-center rounded-[5px] border border-ink ${diagonal ? "bg-ink text-paper" : "bg-paper"}`}>
            {diagonal && (
              <svg viewBox="0 0 12 12" className="size-3" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M2.5 6.3 5 8.8l4.5-5.3" />
              </svg>
            )}
          </span>
          Highlight Resampled Diagonal (Nightcore / Slowed+Reverb)
        </button>
      </div>

      <div className={`grid gap-6 ${maps.length === 2 ? "lg:grid-cols-2" : "max-w-3xl"}`}>
        {maps.map((e) => (
          <div key={e} className="card p-4 md:p-5" style={{ background: metric === "delta" ? "#FFFFFF" : e === "classic" ? "#F9D8E640" : "#D6EBF240" }}>
            <Heatmap engine={e} data={data} index={index} len={len} metric={metric} diagonal={diagonal} active={active} onHover={setHover} onPin={setPinned} />
          </div>
        ))}
      </div>
      {diagonal && (
        <p className="-mt-4 text-sm text-ink-soft">
          Outlined cells are where the pitch is what a record or tape would give at that speed: pitch ≈ round(12·log₂ speed).
        </p>
      )}
      {metric === "delta" && <p className="-mt-4 text-sm text-ink-soft">Green: PeakNetFP finds the song more often. Pink: Classic does.</p>}

      <DetailCard cell={activeCell} coord={active} />

      <div className="grid gap-4 lg:grid-cols-2">
        {hasSlice1 ? (
          <Slice
            title="Pitch robustness at 1× speed"
            xLabel="pitch shift (st)"
            xs={pitchesSorted}
            xFormat={formatPitchTick}
            highlightX={0}
            series={[
              { engine: "classic", ys: s1.classic },
              { engine: "peaknetfp", ys: s1.peaknetfp },
            ]}
          />
        ) : null}
        {hasSlice2 ? (
          <Slice
            title="Speed robustness at +2 st"
            xLabel="playback speed"
            xs={speedsSorted}
            xFormat={formatSpeedTick}
            highlightX={1}
            series={[
              { engine: "classic", ys: s2.classic },
              { engine: "peaknetfp", ys: s2.peaknetfp },
            ]}
          />
        ) : null}
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <Callout
          title="Pitch-only tolerance"
          big={tolP ? range(tolP) : "none"}
          sub={
            <>
              PeakNetFP stays at or above 80 % at 1× speed. Classic: {tolC ? range(tolC) : "none"}. ({len} s clips)
            </>
          }
        />
        <Callout
          title="Resampled diagonal"
          big={diagP ? formatRate(diagP.mean) : "n/a"}
          sub={
            <>
              Mean PeakNetFP hit rate over {diagP?.cells ?? 0} cells where pitch ≈ 12·log₂ speed. Classic: {diagC ? formatRate(diagC.mean) : "n/a"}.
            </>
          }
        />
        <Callout
          title="Pitch estimation error"
          big={mae ? `${mae.mean.toFixed(2)} st` : "n/a"}
          sub={<>Mean absolute error of PeakNetFP&rsquo;s pitch estimate over {mae?.cells ?? 0} cells ({len} s clips).</>}
        />
      </div>

      <p className="text-sm text-ink-soft">
        Top-1 hit rate: the right track ranked first, whatever its score (the paper&rsquo;s metric).{" "}
        {data.dataset?.name ? `${data.dataset.name}` : ""}
        {data.dataset?.queries_per_cell ? ` · ${data.dataset.queries_per_cell} queries per cell` : ""}
        {data.generated_at ? ` · generated ${formatDateTime(data.generated_at)}` : ""}
      </p>
    </div>
  );
}

/** The 2-D benchmark: every speed × every pitch shift, both engines on the same queries. */
export function SpeedPitchEval() {
  const { data, error, isLoading } = useSWR<EvalMatrix2D | null>(MATRIX_URL, fetchMatrix, { revalidateOnFocus: false });
  return (
    <section aria-labelledby="eval-2d" className="mt-16">
      <SectionHeading id="eval-2d" title="Speed × pitch">
        The same queries stretched <em>and</em> pitch-shifted: playback speed across, semitones up and down. Nightcore-style
        resampling lives on the diagonal.
      </SectionHeading>
      {isLoading ? (
        <LoadingBlock label="Loading the speed × pitch benchmark…" className="min-h-48" />
      ) : error ? (
        <ErrorState error={error} title="The speed × pitch benchmark could not be loaded" compact />
      ) : !data ? (
        <EmptyState title="The speed × pitch benchmark has not been run yet">
          <p>
            It is generated offline, never typed in:{" "}
            <code className="rounded bg-paper px-1.5 py-0.5 text-sm">python pipeline/eval_speed_pitch.py</code> writes{" "}
            <code className="rounded bg-paper px-1.5 py-0.5 text-sm">apps/web/public/data/evaluation_matrix.json</code>, and this
            section fills in from that file.
          </p>
        </EmptyState>
      ) : (
        <Loaded data={data} />
      )}
    </section>
  );
}
