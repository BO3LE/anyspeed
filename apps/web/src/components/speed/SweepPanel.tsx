"use client";

import { scaleLog } from "d3-scale";
import { useCallback, useEffect, useRef, useState } from "react";
import { identify, isAbortError } from "@/lib/api/client";
import type { Track } from "@/lib/api/types";
import type { PcmAudio } from "@/lib/audio/decode";
import { CLIP_SECONDS } from "@/lib/audio/excerpt";
import { prepareClip } from "@/lib/audio/resampleBrowser";
import { renderStretchedExcerpt } from "@/lib/audio/sweep";
import { getClientId } from "@/lib/clientId";
import { addToLocalHistory } from "@/lib/history";
import { formatSpeed, formatSpeedTick, PAPER_SPEEDS } from "@/lib/speeds";
import { OUTCOME_LABEL, outcomeFor, type Outcome } from "@/lib/verdict";
import { CHART, Marker, useElementWidth } from "../charts/kit";
import { EngineGlyph, EngineLabel } from "../ui/EngineGlyph";
import { CheckIcon, CrossIcon, MinusIcon, WarnIcon } from "../ui/Icons";
import { ErrorState, Spinner } from "../ui/States";

type CellStatus = "pending" | "running" | "done" | "failed" | "cancelled";

interface SweepCell {
  speed: number;
  status: CellStatus;
  classic?: Outcome;
  peaknet?: Outcome;
  estimate?: number | null;
}

interface SweepState {
  trackId: string;
  cells: SweepCell[];
  running: boolean;
  error: unknown;
}

function freshCells(): SweepCell[] {
  return PAPER_SPEEDS.map((speed) => ({ speed, status: "pending" as const }));
}

function OutcomeMark({ status, outcome }: { status: CellStatus; outcome?: Outcome }) {
  const base = "mx-auto grid size-8 place-items-center rounded-full border";
  if (status === "running") {
    return (
      <span className={`${base} border-ink bg-lime`} title="Running">
        <Spinner size={16} />
        <span className="sr-only">Running</span>
      </span>
    );
  }
  if (status === "failed") {
    return (
      <span className={`${base} border-ink bg-fail-wash`} title="Request failed">
        <WarnIcon size={16} />
        <span className="sr-only">Request failed</span>
      </span>
    );
  }
  if (status !== "done" || !outcome) {
    return (
      <span className={`${base} border-dashed border-ink/40`} title={status === "cancelled" ? "Cancelled" : "Not run yet"}>
        <span className="sr-only">{status === "cancelled" ? "Cancelled" : "Not run yet"}</span>
      </span>
    );
  }
  const style: Record<Outcome, string> = {
    correct: "border-ink bg-ok text-paper",
    wrong: "border-ink bg-fail text-paper",
    not_found: "border-ink bg-paper text-ink",
  };
  const Icon = outcome === "correct" ? CheckIcon : outcome === "wrong" ? CrossIcon : MinusIcon;
  return (
    <span className={`${base} animate-rise ${style[outcome]}`} title={OUTCOME_LABEL[outcome]}>
      <Icon size={16} />
      <span className="sr-only">{OUTCOME_LABEL[outcome]}</span>
    </span>
  );
}

function estimateText(cell: SweepCell): string {
  if (cell.status !== "done") return "";
  return cell.estimate === null || cell.estimate === undefined ? "—" : cell.estimate.toFixed(2);
}

/** Estimated vs. true speed, drawn as the sweep fills in. Points on the diagonal are perfect estimates. */
function EstimateChart({ cells }: { cells: SweepCell[] }) {
  const [ref, width] = useElementWidth();
  const height = 260;
  const margin = { top: 14, right: 16, bottom: 42, left: 50 };
  const size = Math.max(40, width - margin.left - margin.right);
  const x = scaleLog().domain([0.45, 2.2]).range([margin.left, margin.left + size]);
  const y = scaleLog().domain([0.45, 2.2]).range([height - margin.bottom, margin.top]);
  const ticks = [0.5, 0.7, 1, 1.4, 2];
  const points = cells.filter((c) => c.status === "done" && typeof c.estimate === "number");

  return (
    <div ref={ref} className="relative w-full" style={{ height }}>
      {width > 0 && (
        <svg
          width={width}
          height={height}
          className="absolute left-0 top-0"
          role="img"
          aria-label={`PeakNetFP's estimated speed against the true speed for ${points.length} completed runs. Points on the diagonal are exact.`}
        >
          {ticks.map((t) => (
            <g key={t}>
              <line x1={margin.left} x2={margin.left + size} y1={y(t)} y2={y(t)} stroke={CHART.grid} />
              <line x1={x(t)} x2={x(t)} y1={margin.top} y2={height - margin.bottom} stroke={CHART.grid} />
              <text x={margin.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize="11" fill={CHART.muted} fontFamily={CHART.font}>
                {formatSpeedTick(t)}
              </text>
              <text x={x(t)} y={height - margin.bottom + 16} textAnchor="middle" fontSize="11" fill={CHART.muted} fontFamily={CHART.font}>
                {formatSpeedTick(t)}
              </text>
            </g>
          ))}
          <line x1={x(0.45)} y1={y(0.45)} x2={x(2.2)} y2={y(2.2)} stroke={CHART.ink} strokeWidth="1.5" strokeDasharray="6 5" />
          <text x={(margin.left * 2 + size) / 2} y={height - 6} textAnchor="middle" fontSize="12" fill={CHART.soft}>
            true speed
          </text>
          <text transform={`translate(12 ${(margin.top + height - margin.bottom) / 2}) rotate(-90)`} textAnchor="middle" fontSize="12" fill={CHART.soft}>
            estimated speed
          </text>
          {points.map((c) => (
            <Marker
              key={c.speed}
              engine="peaknet"
              x={x(c.speed)}
              y={y(Math.min(2.2, Math.max(0.45, c.estimate as number)))}
              r={5}
              hollow={c.peaknet !== "correct"}
            />
          ))}
          {points.length === 0 && (
            <text x={margin.left + size / 2} y={(margin.top + height - margin.bottom) / 2 - 14} textAnchor="middle" fontSize="13" fill={CHART.muted}>
              estimates appear here as runs finish
            </text>
          )}
        </svg>
      )}
    </div>
  );
}

/**
 * Speed sweep: the paper's 15 time-stretch factors on one song, one request
 * at a time, drawn as each finishes. Cancellable.
 */
export function SweepPanel({
  track,
  audio,
  forceWsola = false,
}: {
  track: Track;
  audio: PcmAudio | null;
  forceWsola?: boolean;
}) {
  const [state, setState] = useState<SweepState | null>(null);
  const abort = useRef<AbortController | null>(null);
  const current = state && state.trackId === track.id ? state : null;
  const cells = current?.cells ?? freshCells();
  const running = current?.running ?? false;

  useEffect(() => () => abort.current?.abort(), []);
  // A different song invalidates a sweep that is still running.
  useEffect(() => {
    abort.current?.abort();
  }, [track.id]);

  const patch = useCallback((trackId: string, speed: number, change: Partial<SweepCell>) => {
    setState((prev) =>
      prev && prev.trackId === trackId
        ? { ...prev, cells: prev.cells.map((c) => (c.speed === speed ? { ...c, ...change } : c)) }
        : prev,
    );
  }, []);

  const run = useCallback(async () => {
    if (!audio) return;
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    const trackId = track.id;
    setState({ trackId, cells: freshCells(), running: true, error: null });

    let failure: unknown = null;
    for (const speed of PAPER_SPEEDS) {
      if (controller.signal.aborted) break;
      patch(trackId, speed, { status: "running" });
      try {
        const excerpt = await renderStretchedExcerpt(audio, speed, CLIP_SECONDS, { forceWsola });
        if (controller.signal.aborted) break;
        const clip = await prepareClip(excerpt);
        const res = await identify(clip.wav, {
          source: "speedlab",
          trueTrackId: trackId,
          trueSpeed: speed,
          clientId: getClientId(),
          debug: false,
          signal: controller.signal,
        });
        addToLocalHistory(res);
        const truth = res.truth ?? { track_id: trackId, speed };
        patch(trackId, speed, {
          status: "done",
          classic: outcomeFor(res.engines.classic, truth) ?? undefined,
          peaknet: outcomeFor(res.engines.peaknet, truth) ?? undefined,
          estimate: res.engines.peaknet.speed,
        });
      } catch (e) {
        if (isAbortError(e) || controller.signal.aborted) break;
        patch(trackId, speed, { status: "failed" });
        failure = e;
        break; // an API failure will not fix itself mid-sweep
      }
    }
    setState((prev) =>
      prev && prev.trackId === trackId
        ? {
            ...prev,
            running: false,
            error: failure,
            cells: prev.cells.map((c) =>
              c.status === "pending" || c.status === "running" ? { ...c, status: "cancelled" as const } : c,
            ),
          }
        : prev,
    );
  }, [audio, forceWsola, patch, track.id]);

  const done = cells.filter((c) => c.status === "done");
  const count = (engine: "classic" | "peaknet") => done.filter((c) => c[engine] === "correct").length;
  const started = current !== null;

  return (
    <div className="grid grid-cols-1 gap-6">
      <div className="flex flex-wrap items-center gap-3">
        {running ? (
          <button type="button" className="btn btn-ghost" onClick={() => abort.current?.abort()}>
            Cancel sweep
          </button>
        ) : (
          <button type="button" className="btn btn-dark" onClick={() => void run()} disabled={!audio}>
            {started ? "Run the sweep again" : `Run all ${PAPER_SPEEDS.length} speeds`}
          </button>
        )}
        <p role="status" className="text-ink-soft">
          {running
            ? `Running ${done.length + 1} of ${PAPER_SPEEDS.length}…`
            : started
              ? `${done.length} of ${PAPER_SPEEDS.length} speeds finished.`
              : `One ${CLIP_SECONDS}-second excerpt from the middle of the song per speed, sent one after another.`}
        </p>
      </div>

      {current?.error ? (
        <ErrorState error={current.error} title="The sweep stopped" onRetry={() => void run()} compact />
      ) : null}

      {/* Wide screens: speeds as columns */}
      <div className="hidden lg:block">
        <table className="w-full table-fixed border-separate border-spacing-y-2 text-center" data-testid="sweep-grid">
          <caption className="sr-only">Outcome per engine at each of the paper&rsquo;s 15 speeds</caption>
          <thead>
            <tr>
              <th scope="col" className="w-36 text-left text-sm font-normal text-ink-soft">
                speed
              </th>
              {cells.map((c) => (
                <th key={c.speed} scope="col" className={`num text-xs font-medium ${c.speed === 1 ? "rounded-md bg-lime" : ""}`}>
                  {formatSpeedTick(c.speed)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(["classic", "peaknet"] as const).map((engine) => (
              <tr key={engine}>
                <th scope="row" className="text-left font-semibold">
                  <EngineLabel engine={engine} />
                </th>
                {cells.map((c) => (
                  <td key={c.speed} className="py-1">
                    <OutcomeMark status={c.status} outcome={c[engine]} />
                  </td>
                ))}
              </tr>
            ))}
            <tr>
              <th scope="row" className="text-left text-sm font-normal text-ink-soft">
                <EngineGlyph engine="peaknet" size={12} className="mr-1 inline" /> estimated speed
              </th>
              {cells.map((c) => (
                <td key={c.speed} className="num text-xs">
                  {estimateText(c)}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>

      {/* Narrow screens: speeds as rows */}
      <div className="lg:hidden">
        <table className="w-full border-collapse text-center">
          <caption className="sr-only">Outcome per engine at each of the paper&rsquo;s 15 speeds</caption>
          <thead>
            <tr className="text-sm">
              <th scope="col" className="py-2 text-left font-normal text-ink-soft">
                speed
              </th>
              <th scope="col" className="py-2 font-semibold">
                <EngineLabel engine="classic" />
              </th>
              <th scope="col" className="py-2 font-semibold">
                <EngineLabel engine="peaknet" />
              </th>
              <th scope="col" className="py-2 text-right font-normal text-ink-soft">
                est. speed
              </th>
            </tr>
          </thead>
          <tbody>
            {cells.map((c) => (
              <tr key={c.speed} className={`border-t border-ink/10 ${c.speed === 1 ? "bg-lime/40" : ""}`}>
                <th scope="row" className="num py-1.5 text-left text-sm font-medium">
                  {formatSpeedTick(c.speed)}
                </th>
                <td className="py-1.5">
                  <OutcomeMark status={c.status} outcome={c.classic} />
                </td>
                <td className="py-1.5">
                  <OutcomeMark status={c.status} outcome={c.peaknet} />
                </td>
                <td className="num py-1.5 text-right text-sm">{estimateText(c)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-ink-soft">
        <span className="inline-flex items-center gap-1.5">
          <span className="grid size-5 place-items-center rounded-full border border-ink bg-ok text-paper"><CheckIcon size={11} /></span> correct song
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="grid size-5 place-items-center rounded-full border border-ink bg-fail text-paper"><CrossIcon size={11} /></span> wrong song
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="grid size-5 place-items-center rounded-full border border-ink bg-paper"><MinusIcon size={11} /></span> not found
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="size-5 rounded-full border border-dashed border-ink/40" /> not run
        </span>
      </div>

      {started && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
          <div className="grid content-start gap-4">
            {(["classic", "peaknet"] as const).map((engine) => (
              <div key={engine} className="rounded-2xl border border-ink p-4" style={{ background: engine === "classic" ? "#FDE3EE" : "#DCF1F6" }}>
                <p className="font-semibold">
                  <EngineLabel engine={engine} />
                </p>
                <p className="mt-1 text-4xl font-semibold tracking-tight" data-testid={`sweep-score-${engine}`}>
                  {count(engine)}
                  <span className="text-xl font-medium text-ink-soft"> / {done.length} correct</span>
                </p>
              </div>
            ))}
            <p className="text-sm text-ink-soft">
              This is one song, so treat it as a demonstration. The Evaluation page has the full test over
              thousands of queries.
            </p>
          </div>
          <div className="rounded-2xl border border-ink p-4">
            <p className="font-semibold">
              <EngineGlyph engine="peaknet" size={14} className="mr-1.5 inline -translate-y-px" />
              Estimated vs. true speed
            </p>
            <p className="mb-2 text-sm text-ink-soft">
              On the dashed line the estimate is exact. Hollow markers are runs where the song itself was not
              identified correctly. Last finished: {done.length ? formatSpeed(done[done.length - 1].speed) : "—"}.
            </p>
            <EstimateChart cells={cells} />
          </div>
        </div>
      )}
    </div>
  );
}
