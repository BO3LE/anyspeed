"use client";

import { useState } from "react";
import { ApiError } from "@/lib/api/errors";
import { useEval } from "@/lib/api/hooks";
import type { EngineName, EvalEngine, EvalMatrix, EvalResponse } from "@/lib/api/types";
import { formatDateTime, formatInt, formatPercent } from "@/lib/format";
import { ENGINES } from "@/lib/site";
import { formatSpeedTick } from "@/lib/speeds";
import { Legend, LegendItem, SeriesKey } from "../charts/kit";
import { EngineGlyph, EngineLabel } from "../ui/EngineGlyph";
import { SectionHeading } from "../ui/PageHeader";
import { EmptyState, ErrorState, LoadingBlock } from "../ui/States";
import { formatRateCell, HeatTable } from "./HeatTable";
import { RateChart } from "./RateChart";
import { SpeedErrorChart } from "./SpeedErrorChart";

type MetricKey = "found_rate" | "hit_rate" | "false_accept_rate";

const METRICS: { key: MetricKey; label: string; short: string; axis: string }[] = [
  { key: "found_rate", label: "Identified", short: "right song, confidently", axis: "identified" },
  { key: "hit_rate", label: "Top-1 hit rate", short: "the paper's metric", axis: "top-1 hit rate" },
  { key: "false_accept_rate", label: "False accepts", short: "wrong song reported", axis: "false accepts" },
];

function matrixOf(engine: EvalEngine, key: MetricKey): EvalMatrix | null {
  const m = engine[key];
  return Array.isArray(m) && m.length > 0 ? m : null;
}

function rowAt(matrix: EvalMatrix | null, li: number, n: number): (number | null)[] {
  const row = matrix?.[li];
  return Array.from({ length: n }, (_, i) => (row && typeof row[i] === "number" ? (row[i] as number) : null));
}

/** Contiguous range of speeds around 1× where the rate stays at or above `floor`. */
function rangeAbove(speeds: number[], values: (number | null)[], floor: number): [number, number] | null {
  let centre = 0;
  speeds.forEach((s, i) => {
    if (Math.abs(Math.log(s)) < Math.abs(Math.log(speeds[centre]))) centre = i;
  });
  const ok = (i: number) => values[i] !== null && (values[i] as number) >= floor;
  if (!ok(centre)) return null;
  let lo = centre;
  let hi = centre;
  while (lo > 0 && ok(lo - 1)) lo--;
  while (hi < speeds.length - 1 && ok(hi + 1)) hi++;
  return [speeds[lo], speeds[hi]];
}

function valueAt(speeds: number[], values: (number | null)[], speed: number): number | null {
  const i = speeds.findIndex((s) => Math.abs(s - speed) < 1e-6);
  return i >= 0 ? values[i] : null;
}

function pct(v: number | null): string {
  return v === null ? "n/a" : `${formatRateCell(v)}%`;
}

export function Segmented<T extends string | number>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: T; label: string; hint?: string }[];
  value: T;
  onChange: (v: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap items-center gap-2">
      <span className="eyebrow text-ink-soft">{label}</span>
      <div className="flex flex-wrap gap-1 rounded-2xl border border-ink bg-paper p-1">
        {options.map((o) => (
          <button
            key={String(o.value)}
            type="button"
            aria-pressed={o.value === value}
            onClick={() => onChange(o.value)}
            className={`rounded-xl px-3 py-1.5 text-sm font-medium transition-colors ${
              o.value === value ? "bg-ink text-paper" : "hover:bg-mist"
            }`}
          >
            {o.label}
            {o.hint && <span className={`ml-1.5 font-normal ${o.value === value ? "text-paper/70" : "text-ink-soft"}`}>· {o.hint}</span>}
          </button>
        ))}
      </div>
    </div>
  );
}

function EngineSummary({
  engine,
  speeds,
  values,
  threshold,
  metric,
}: {
  engine: EngineName;
  speeds: number[];
  values: (number | null)[];
  threshold?: number;
  metric: MetricKey;
}) {
  const at1 = valueAt(speeds, values, 1);
  const lo = valueAt(speeds, values, speeds[0]);
  const hi = valueAt(speeds, values, speeds[speeds.length - 1]);
  const range = metric === "false_accept_rate" ? null : rangeAbove(speeds, values, 0.9);
  return (
    <div className="card overflow-hidden">
      <div
        className="flex flex-wrap items-center justify-between gap-2 border-b border-ink px-5 py-3"
        style={{ background: engine === "peaknet" ? "#6EC6D9" : "#F683B4" }}
      >
        <span className="inline-flex items-center gap-2 text-xl font-semibold">
          <span className="grid size-8 place-items-center rounded-full border border-ink bg-paper">
            <EngineGlyph engine={engine} size={17} />
          </span>
          {ENGINES[engine].name}
        </span>
        {threshold !== undefined && <span className="num text-sm">threshold {threshold}</span>}
      </div>
      <dl className="grid grid-cols-3 divide-x divide-ink/15 px-1 py-4 text-center">
        {(
          [
            [`at ${formatSpeedTick(speeds[0])}`, lo],
            ["at 1×", at1],
            [`at ${formatSpeedTick(speeds[speeds.length - 1])}`, hi],
          ] as const
        ).map(([label, v]) => (
          <div key={label} className="px-2">
            <dt className="num text-sm text-ink-soft">{label}</dt>
            <dd className="mt-0.5 text-3xl font-semibold tracking-tight md:text-4xl">{pct(v)}</dd>
          </div>
        ))}
      </dl>
      {metric !== "false_accept_rate" && (
        <p className="border-t border-ink/15 px-5 py-3 text-sm">
          {range
            ? range[0] === speeds[0] && range[1] === speeds[speeds.length - 1]
              ? "Stays at or above 90% across the whole range."
              : range[0] === range[1]
                ? `At or above 90% only at ${formatSpeedTick(range[0])}.`
                : `At or above 90% only from ${formatSpeedTick(range[0])} to ${formatSpeedTick(range[1])}.`
            : "Below 90% even at original speed."}
        </p>
      )}
    </div>
  );
}

function Dashboard({ data }: { data: EvalResponse }) {
  const { speeds, lengths_s: lengths } = data;
  const [lengthIndex, setLengthIndex] = useState(lengths.length - 1);
  const hasFound = !!matrixOf(data.engines.classic, "found_rate") && !!matrixOf(data.engines.peaknet, "found_rate");
  const hasFalse = !!matrixOf(data.engines.classic, "false_accept_rate") || !!matrixOf(data.engines.peaknet, "false_accept_rate");
  const [metricChoice, setMetric] = useState<MetricKey>("found_rate");
  const metric: MetricKey = metricChoice === "found_rate" && !hasFound ? "hit_rate" : metricChoice;
  const li = Math.min(lengthIndex, lengths.length - 1);

  const matrices = {
    classic: matrixOf(data.engines.classic, metric),
    peaknet: matrixOf(data.engines.peaknet, metric),
  };
  const series = {
    classic: rowAt(matrices.classic, li, speeds.length),
    peaknet: rowAt(matrices.peaknet, li, speeds.length),
  };
  const queries = {
    classic: rowAt(data.engines.classic.queries ?? null, li, speeds.length),
    peaknet: rowAt(data.engines.peaknet.queries ?? null, li, speeds.length),
  };

  let maxValue = 0;
  for (const m of [matrices.classic, matrices.peaknet]) {
    for (const row of m ?? []) for (const v of row) if (typeof v === "number" && v > maxValue) maxValue = v;
  }
  const yMax = metric === "false_accept_rate" ? Math.max(0.05, Math.ceil(maxValue * 20) / 20) : 1;
  const meta = METRICS.find((m) => m.key === metric)!;
  const thresholds = {
    classic: data.engines.classic.threshold ?? data.thresholds?.classic,
    peaknet: data.engines.peaknet.threshold ?? data.thresholds?.peaknet,
  };

  const mae = data.engines.peaknet.speed_mae ?? null;
  const within = data.engines.peaknet.speed_within_5pct ?? null;
  const maeRow = rowAt(mae, li, speeds.length);
  const withinRow = rowAt(within, li, speeds.length);
  const maeHere = maeRow.filter((v): v is number => v !== null);
  const withinHere = withinRow.filter((v): v is number => v !== null);
  const firstSpeedLength = lengths.find((_, i) => (mae?.[i] ?? []).some((v) => typeof v === "number"));

  const metricOptions = METRICS.filter(
    (m) => (m.key !== "found_rate" || hasFound) && (m.key !== "false_accept_rate" || hasFalse),
  ).map((m) => ({ value: m.key, label: m.label, hint: m.short }));

  return (
    <div className="grid grid-cols-1 gap-14 md:gap-20">
      <section aria-labelledby="eval-accuracy">
        <SectionHeading id="eval-accuracy" title="Accuracy against speed">
          The same clips, sped up or slowed down, given to both engines. Pick what to measure and how long the
          clip is.
        </SectionHeading>

        {/* One filter row scoping everything in this section. */}
        <div className="mb-6 flex flex-wrap items-center gap-x-8 gap-y-3">
          <Segmented label="Measure" options={metricOptions} value={metric} onChange={setMetric} />
          <Segmented
            label="Clip length"
            options={lengths.map((l, i) => ({ value: i, label: `${l} s` }))}
            value={li}
            onChange={setLengthIndex}
          />
        </div>

        <div className="mb-6 grid gap-5 md:grid-cols-2">
          <EngineSummary engine="classic" speeds={speeds} values={series.classic} threshold={thresholds.classic} metric={metric} />
          <EngineSummary engine="peaknet" speeds={speeds} values={series.peaknet} threshold={thresholds.peaknet} metric={metric} />
        </div>

        <div className="card p-5 md:p-8">
          <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
            <div>
              <h3 className="text-xl font-semibold md:text-2xl">
                {metric === "found_rate" && "Identified: right song, confidently"}
                {metric === "hit_rate" && "Top-1 hit rate — the paper's metric"}
                {metric === "false_accept_rate" && "False accepts: a wrong song reported as found"}
                <span className="font-normal text-ink-soft"> · {lengths[li]} s clips</span>
              </h3>
            </div>
            <Legend>
              <LegendItem swatch={<SeriesKey engine="classic" />}>Classic</LegendItem>
              <LegendItem swatch={<SeriesKey engine="peaknet" />}>PeakNetFP</LegendItem>
            </Legend>
          </div>
          <RateChart
            speeds={speeds}
            series={series}
            queries={queries}
            yMax={yMax}
            yLabel={meta.axis}
            ariaLabel={`${meta.label} against playback speed for ${lengths[li]} second clips, Classic and PeakNetFP.`}
          />
          <div className="mt-4 max-w-4xl text-ink-soft" data-testid="metric-caption">
            {metric === "found_rate" && (
              <p>
                A query counts only if the right song came first <strong className="text-ink">and</strong> its
                score cleared the engine&rsquo;s threshold — exactly what the app shows as &ldquo;Found&rdquo;.
              </p>
            )}
            {metric === "hit_rate" && (
              <p>
                Top-1 only asks whether the right song ranked first, whatever its score. That is generous to
                Classic here: with a small database, a handful of chance hash matches is enough to rank first, so
                Classic can look decent at extreme speeds even though it would never report those as found.
                {data.dataset.database && (
                  <>
                    {" "}
                    Database used: <span className="text-ink">{data.dataset.database}</span>.
                  </>
                )}
              </p>
            )}
            {metric === "false_accept_rate" && (
              <p>The share of queries where an engine confidently reported a song that was not the right one. Lower is better.</p>
            )}
            {metric !== "hit_rate" && data.engines.peaknet.pitch_search && (
              <p className="mt-2" data-testid="pitch-search-caption">
                PeakNetFP&rsquo;s numbers here include the pitch search, AnySpeed&rsquo;s own addition around the network (it is not
                part of the paper). None of these clips is pitch-shifted, so it has little to do here; what it does for
                pitch-shifted clips is measured separately, in the speed × pitch benchmark.
              </p>
            )}
          </div>
        </div>
      </section>

      <section aria-labelledby="eval-grid">
        <SectionHeading id="eval-grid" title="Every length × every speed">
          The paper&rsquo;s table layout: {lengths.length} clip lengths by {speeds.length} speeds, for the measure
          selected above ({meta.label.toLowerCase()}). Click a clip length to select it.
        </SectionHeading>
        <div className="card grid gap-8 p-5 md:p-8">
          {(["classic", "peaknet"] as const).map((e) =>
            matrices[e] ? (
              <HeatTable
                key={e}
                engine={e}
                speeds={speeds}
                lengths={lengths}
                matrix={matrices[e] as EvalMatrix}
                selectedLength={li}
                onSelectLength={setLengthIndex}
                max={yMax}
                unitNote="%"
              />
            ) : (
              <p key={e} className="text-ink-soft">
                <EngineLabel engine={e} /> — this measure is not in the evaluation file.
              </p>
            ),
          )}
        </div>
      </section>

      <section aria-labelledby="eval-speed">
        <SectionHeading id="eval-speed" title="How good is the speed estimate?">
          PeakNetFP reads the playback speed off the slope of its match line. This is how far that reading is
          from the truth.
        </SectionHeading>
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
          <div className="card min-w-0 p-5 md:p-8">
            <h3 className="mb-1 text-xl font-semibold md:text-2xl">
              <EngineGlyph engine="peaknet" size={18} className="mr-2 inline -translate-y-0.5" />
              Mean error of the estimated speed
            </h3>
            <p className="mb-3 text-ink-soft">
              In speed units: ±0.01× means an estimate of 1.36× for a true 1.35×. Measured over correct answers.
            </p>
            {maeHere.length === 0 && firstSpeedLength !== undefined && (
              <p className="mb-3 rounded-xl border border-ink bg-peaknet-wash px-4 py-2.5" data-testid="speed-short-note">
                {lengths[li]} s clips are too short to estimate speed — the engine reports none below{" "}
                {firstSpeedLength} s. The grey lines show the longer clips.
              </p>
            )}
            <SpeedErrorChart speeds={speeds} lengths={lengths} mae={mae ?? []} selectedLength={li} />
          </div>
          <div className="grid content-start gap-5">
            <div className="card bg-peaknet-wash p-5">
              <p className="eyebrow text-ink-soft">Typical error · {lengths[li]} s clips</p>
              <p className="mt-1 text-4xl font-semibold tracking-tight">
                {maeHere.length ? `±${(maeHere.reduce((a, b) => a + b, 0) / maeHere.length).toFixed(3)}×` : "n/a"}
              </p>
              <p className="mt-1 text-sm text-ink-soft">
                {maeHere.length
                  ? `mean absolute error, averaged over the ${maeHere.length} speeds`
                  : "clip too short to estimate speed"}
              </p>
            </div>
            <div className="card bg-peaknet-wash p-5">
              <p className="eyebrow text-ink-soft">Within 5% of the truth · {lengths[li]} s clips</p>
              <p className="mt-1 text-4xl font-semibold tracking-tight">
                {withinHere.length ? formatPercent(Math.min(...withinHere), 1) : "n/a"}
              </p>
              <p className="mt-1 text-sm text-ink-soft">
                {withinHere.length
                  ? "of correct answers, at the worst of the tested speeds"
                  : "clip too short to estimate speed"}
              </p>
            </div>
          </div>
        </div>
      </section>

      <section aria-labelledby="eval-data" className="grid gap-5 lg:grid-cols-2">
        <div className="card p-6 md:p-8">
          <h2 id="eval-data" className="text-2xl font-medium">
            <span className="hl">The test set</span>
          </h2>
          <dl className="mt-5 grid gap-4">
            <Fact label="Dataset">{data.dataset.name}</Fact>
            <div className="grid grid-cols-2 gap-4">
              <Fact label="Tracks">{formatInt(data.dataset.tracks)}</Fact>
              <Fact label="Queries per cell">{formatInt(data.dataset.queries_per_cell)}</Fact>
              <Fact label="Speeds tested">{speeds.length}</Fact>
              <Fact label="Clip lengths">{lengths.map((l) => `${l} s`).join(", ")}</Fact>
            </div>
            <Fact label="Stretch tool">{data.dataset.stretch_tool}</Fact>
            {data.dataset.stretched_audio && <Fact label="Stretched audio">{data.dataset.stretched_audio}</Fact>}
            {data.dataset.database && <Fact label="Database searched">{data.dataset.database}</Fact>}
            {(thresholds.classic !== undefined || thresholds.peaknet !== undefined) && (
              <Fact label="Decision thresholds">
                {thresholds.classic !== undefined && (
                  <span className="mr-4 inline-flex items-center gap-1.5">
                    <EngineGlyph engine="classic" size={13} /> {thresholds.classic} aligned hashes
                  </span>
                )}
                {thresholds.peaknet !== undefined && (
                  <span className="inline-flex items-center gap-1.5">
                    <EngineGlyph engine="peaknet" size={13} /> {thresholds.peaknet} mean similarity
                  </span>
                )}
              </Fact>
            )}
            <Fact label="Evaluation generated">{formatDateTime(data.generated_at)}</Fact>
          </dl>
        </div>

        <div className="on-dark card bg-ink p-6 text-paper shadow-hard-lime md:p-8">
          <p className="eyebrow text-lime">Quoted from the paper — not our measurements</p>
          <h2 className="mt-2 text-2xl font-medium">What the paper reports</h2>
          {data.paper.reference && <p className="mt-3 text-paper/75">{data.paper.reference}</p>}
          {data.paper.claims.length > 0 ? (
            <ul className="mt-5 grid gap-4">
              {data.paper.claims.map((c, i) => (
                <li key={i} className="rounded-2xl border border-paper/30 p-4">
                  <p className="text-lg leading-snug">{c.text}</p>
                  <p className="num mt-2 text-sm text-lime">{c.source}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-5 text-paper/75">The evaluation file does not quote any figures from the paper.</p>
          )}
          {data.paper.note && <p className="mt-5 border-t border-paper/25 pt-4 text-sm text-paper/75">{data.paper.note}</p>}
        </div>
      </section>
    </div>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="eyebrow text-ink-soft">{label}</dt>
      <dd className="mt-1 text-lg leading-snug">{children}</dd>
    </div>
  );
}

export function EvalDashboard() {
  const { data, error, isLoading, mutate } = useEval();

  if (isLoading && !data) return <LoadingBlock label="Loading the evaluation…" className="min-h-80" />;
  if (error && !data) {
    if (error instanceof ApiError && (error.code === "eval_unavailable" || error.status === 404)) {
      return (
        <EmptyState title="The evaluation has not been run yet">
          <p>
            The offline evaluation produces this page&rsquo;s numbers. Until it has been generated there is
            nothing to chart — no placeholder figures are shown.
          </p>
          <button type="button" className="btn btn-ghost btn-sm mt-5" onClick={() => void mutate()}>
            Check again
          </button>
        </EmptyState>
      );
    }
    return <ErrorState error={error} onRetry={() => void mutate()} />;
  }
  if (!data) return null;
  if (!data.speeds?.length || !data.lengths_s?.length) {
    return <EmptyState title="The evaluation file is empty">It lists no speeds or clip lengths to chart.</EmptyState>;
  }
  return <Dashboard data={data} />;
}
