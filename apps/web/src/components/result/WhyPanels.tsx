import type { ClassicDebug, EngineResult, IdentifyResponse, PeakNetDebug } from "@/lib/api/types";
import { formatClock, formatInt } from "@/lib/format";
import { describeSpeed, formatSpeed } from "@/lib/speeds";
import { Constellation } from "../charts/Constellation";
import { Legend, LegendItem } from "../charts/kit";
import { MatchScatter } from "../charts/MatchScatter";
import { OffsetHistogram } from "../charts/OffsetHistogram";
import { EngineGlyph, EngineLabel } from "../ui/EngineGlyph";
import { MIN_SPEED_CLIP_S } from "./EngineCard";

function Panel({ step, title, children }: { step: string; title: string; children: React.ReactNode }) {
  return (
    <section className="grid grid-cols-1 gap-3">
      <h4 className="flex items-baseline gap-2.5 text-lg font-semibold">
        <span className="num grid size-6 flex-none translate-y-[-1px] place-items-center rounded-full bg-ink text-xs text-paper">
          {step}
        </span>
        {title}
      </h4>
      {children}
    </section>
  );
}

function Caption({ children }: { children: React.ReactNode }) {
  return <p className="text-sm leading-relaxed text-ink-soft">{children}</p>;
}

function DashKey() {
  return (
    <svg width="26" height="10" aria-hidden>
      <line x1="1" y1="5" x2="25" y2="5" stroke="#191A23" strokeWidth="1.5" strokeDasharray="6 5" />
    </svg>
  );
}

function SolidKey() {
  return (
    <svg width="26" height="10" aria-hidden>
      <line x1="1" y1="5" x2="25" y2="5" stroke="#191A23" strokeWidth="2" />
    </svg>
  );
}

function ClassicWhy({ result, duration }: { result: EngineResult<ClassicDebug>; duration: number }) {
  const debug = result.debug;
  if (!debug) return <NoDebug />;

  // The diagonal Classic needs: slope 1, through the offset of its tallest histogram bin.
  let offset: number | null = result.offset_s;
  if (offset === null && debug.histogram.counts.length > 0) {
    let best = 0;
    debug.histogram.counts.forEach((c, i) => {
      if (c > debug.histogram.counts[best]) best = i;
    });
    offset = debug.histogram.offsets_s[best] + debug.histogram.bin_s / 2;
  }

  return (
    <div className="grid grid-cols-1 gap-7">
      <Panel step="1" title="Constellation → hashes">
        <Constellation
          engine="classic"
          peaks={debug.peaks}
          duration={duration}
          ariaLabel={`Constellation map of ${debug.n_peaks} spectral peaks in the clip, with lines showing how peaks are paired into hashes.`}
        />
        <Caption>
          <strong className="text-ink">{formatInt(debug.n_peaks)}</strong> peaks became{" "}
          <strong className="text-ink">{formatInt(debug.n_hashes)}</strong> hashes of (f1, f2, Δt);{" "}
          <strong className="text-ink">{formatInt(debug.n_hash_hits)}</strong> of them exist somewhere in the
          database. The pink lines sketch how neighbouring peaks are paired.
        </Caption>
      </Panel>

      <Panel step="2" title="Do the matches line up?">
        <Legend>
          <LegendItem swatch={<EngineGlyph engine="classic" size={12} />}>a hash also found in the song</LegendItem>
          <LegendItem swatch={<DashKey />}>where they must fall at 1× (slope 1)</LegendItem>
        </Legend>
        <MatchScatter
          engine="classic"
          points={debug.matches.map(([x, y]) => ({ x, y }))}
          clipDuration={duration}
          expected={offset !== null ? { slope: 1, intercept: offset } : null}
          ariaLabel={`Scatter of ${debug.matches.length} matching hashes: time in the clip against time in the song, with the slope-1 diagonal Classic expects.`}
        />
        <Caption>
          Classic only counts hashes that sit on one slope-1 diagonal. Change the speed and Δt changes, so most
          hashes stop matching and the few that remain drift off the line.
        </Caption>
      </Panel>

      <Panel step="3" title="Offset histogram = the score">
        <OffsetHistogram
          histogram={debug.histogram}
          threshold={result.threshold}
          ariaLabel={`Histogram of song-time minus clip-time for matching hashes. Tallest bin ${result.score}, threshold ${result.threshold}.`}
        />
        <Caption>
          Tallest bin: <strong className="text-ink">{formatInt(result.score)}</strong> aligned hashes; a match
          needs <strong className="text-ink">{formatInt(result.threshold)}</strong>.{" "}
          {result.matched ? "One clear spike — that is a match." : "No bin stands out, so there is no match."}
        </Caption>
      </Panel>
    </div>
  );
}

function PeakNetWhy({ result, duration }: { result: EngineResult<PeakNetDebug>; duration: number }) {
  const debug = result.debug;
  if (!debug) return <NoDebug />;
  const line = debug.line;

  return (
    <div className="grid grid-cols-1 gap-7">
      <Panel step="1" title="Constellation → fingerprints">
        <Constellation
          engine="peaknet"
          peaks={debug.peaks}
          duration={duration}
          ariaLabel={`Constellation map of the clip's spectral peaks, divided into ${debug.n_segments} overlapping one-second segments.`}
        />
        <Caption>
          The same peaks, cut into <strong className="text-ink">{formatInt(debug.n_segments)}</strong> overlapping
          1 s segments (teal bars). Each segment&rsquo;s{" "}
          <strong className="text-ink">{formatInt(debug.n_peaks)}</strong> strongest peaks go through the network
          and come out as one fingerprint. Brighter stars are louder peaks.
        </Caption>
      </Panel>

      <Panel step="2" title="Segment matches and the fitted line">
        <Legend>
          <LegendItem swatch={<EngineGlyph engine="peaknet" size={12} />}>
            a segment matched in the song (bolder = more similar)
          </LegendItem>
          {line && <LegendItem swatch={<SolidKey />}>fitted line</LegendItem>}
          {line && <LegendItem swatch={<DashKey />}>1× for comparison</LegendItem>}
        </Legend>
        <MatchScatter
          engine="peaknet"
          points={debug.matches.map(([x, y, w]) => ({ x, y, w }))}
          clipDuration={duration}
          fit={line ? { slope: line.slope, intercept: line.intercept_s } : null}
          expected={line ? { slope: 1, intercept: line.intercept_s } : null}
          ariaLabel={`Scatter of ${debug.matches.length} segment matches: time in the clip against time in the song${
            line ? `, with a fitted line of slope ${line.slope.toFixed(2)}` : ""
          }.`}
        />
        <Caption>
          Every segment is searched on its own, so a speed change does not break the match — it only tilts the
          line the matches fall on.
        </Caption>
      </Panel>

      <Panel step="3" title="The slope is the speed">
        {line ? (
          <div className="grid gap-3 rounded-2xl border border-ink bg-peaknet-wash p-5 sm:grid-cols-[auto_1fr] sm:items-center sm:gap-6">
            <svg viewBox="0 0 120 90" className="h-24 w-32" role="img" aria-label={`A line with slope ${line.slope.toFixed(2)} next to a dashed slope-1 line.`}>
              <line x1="12" y1="78" x2="112" y2="78" stroke="#191A23" strokeWidth="1.5" />
              <line x1="12" y1="78" x2="12" y2="6" stroke="#191A23" strokeWidth="1.5" />
              <line x1="12" y1="78" x2="84" y2="6" stroke="#191A23" strokeWidth="1.5" strokeDasharray="5 4" opacity="0.6" />
              <line
                x1="12"
                y1="78"
                x2={line.slope >= 1 ? 12 + 72 / line.slope : 84}
                y2={line.slope >= 1 ? 6 : 78 - 72 * line.slope}
                stroke="#2FA8C4"
                strokeWidth="4"
                strokeLinecap="round"
              />
            </svg>
            <div>
              <p className="num text-sm text-ink-soft">
                song time = <strong className="text-ink">{line.slope.toFixed(3)}</strong> × clip time +{" "}
                {line.intercept_s.toFixed(1)} s
              </p>
              <p className="mt-1 text-lg">
                Each second of your clip covers <strong>{line.slope.toFixed(2)} s</strong> of the song, so it is
                playing at <strong>{formatSpeed(line.slope)}</strong> ({describeSpeed(line.slope)}), starting about{" "}
                {formatClock(Math.max(0, line.intercept_s))} into the track.
              </p>
            </div>
          </div>
        ) : (
          <div className="rounded-2xl border border-dashed border-ink/60 bg-mist p-5 text-ink-soft">
            {duration < MIN_SPEED_CLIP_S
              ? `This clip is shorter than ${MIN_SPEED_CLIP_S} s — too short to estimate speed. Finding the song does not need the line; measuring the speed does.`
              : "No line could be fitted — the segment matches do not agree on one song position."}
          </div>
        )}
      </Panel>
    </div>
  );
}

function NoDebug() {
  return (
    <p className="rounded-2xl border border-dashed border-ink/50 bg-mist p-5 text-ink-soft">
      The API did not include debug data for this run, so there is nothing to draw.
    </p>
  );
}

/** "How each engine saw the clip": constellation, match scatter, histogram / speed read-out. */
export function WhyPanels({ response }: { response: IdentifyResponse }) {
  const duration = response.clip.duration_s;
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <div className="card-flat min-w-0 p-5 md:p-7">
        <h3 className="mb-5 inline-flex items-center gap-2 rounded-lg bg-classic-wash px-3 py-1.5 text-xl font-semibold">
          <EngineLabel engine="classic" size={18} />
        </h3>
        <ClassicWhy result={response.engines.classic} duration={duration} />
      </div>
      <div className="card-flat min-w-0 p-5 md:p-7">
        <h3 className="mb-5 inline-flex items-center gap-2 rounded-lg bg-peaknet-wash px-3 py-1.5 text-xl font-semibold">
          <EngineLabel engine="peaknet" size={18} />
        </h3>
        <PeakNetWhy result={response.engines.peaknet} duration={duration} />
      </div>
    </div>
  );
}
