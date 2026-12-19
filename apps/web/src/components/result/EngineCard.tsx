import type { EngineResult, Track } from "@/lib/api/types";
import { formatClock, formatMs, formatPercent, formatScore } from "@/lib/format";
import { ENGINES } from "@/lib/site";
import { describeSpeed, describePitch, formatPitch, formatSpeed, speedError } from "@/lib/speeds";
import { OUTCOME_LABEL, outcomeFor, type Outcome } from "@/lib/verdict";
import { EngineGlyph } from "../ui/EngineGlyph";
import { CheckIcon, CrossIcon, ExternalIcon, MinusIcon } from "../ui/Icons";

function StatusPill({ matched }: { matched: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border border-ink px-3 py-1 text-sm font-semibold ${
        matched ? "bg-ok-wash" : "bg-fail-wash"
      }`}
    >
      <span className={`grid size-5 place-items-center rounded-full text-paper ${matched ? "bg-ok" : "bg-fail"}`}>
        {matched ? <CheckIcon size={13} /> : <CrossIcon size={13} />}
      </span>
      {matched ? "Found" : "Not found"}
    </span>
  );
}

export function OutcomeBadge({ outcome, size = "md" }: { outcome: Outcome; size?: "sm" | "md" }) {
  const styles: Record<Outcome, string> = {
    correct: "bg-ok text-paper",
    wrong: "bg-fail text-paper",
    not_found: "bg-paper text-ink",
  };
  const Icon = outcome === "correct" ? CheckIcon : outcome === "wrong" ? CrossIcon : MinusIcon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border border-ink font-semibold ${styles[outcome]} ${
        size === "sm" ? "px-2 py-0.5 text-xs" : "px-3 py-1 text-sm"
      }`}
    >
      <Icon size={size === "sm" ? 12 : 14} />
      {OUTCOME_LABEL[outcome]}
    </span>
  );
}

export function TrackLinks({ track, className = "" }: { track: Track; className?: string }) {
  return (
    <p className={`flex flex-wrap items-center gap-x-4 gap-y-1 text-sm ${className}`}>
      <span>
        License:{" "}
        {track.license.url ? (
          <a href={track.license.url} target="_blank" rel="noopener noreferrer license" className="link">
            {track.license.name}
            <ExternalIcon size={12} className="ml-1 inline -translate-y-px" />
          </a>
        ) : (
          track.license.name
        )}
      </span>
      {track.fma_url && (
        <a href={track.fma_url} target="_blank" rel="noopener noreferrer" className="link whitespace-nowrap">
          Track page on FMA
          <ExternalIcon size={12} className="ml-1 inline -translate-y-px" />
        </a>
      )}
    </p>
  );
}

function Bar({ value, color, marker }: { value: number; color: string; marker?: number }) {
  return (
    <div className="relative h-3 w-full rounded-full border border-ink bg-mist">
      <div
        className="h-full rounded-full transition-[width] duration-500"
        style={{ width: `${Math.min(100, Math.max(0, value * 100))}%`, background: color }}
      />
      {marker !== undefined && (
        <span
          aria-hidden
          className="absolute -top-1.5 h-[22px] w-0.5 bg-ink"
          style={{ left: `calc(${Math.min(100, Math.max(0, marker * 100))}% - 1px)` }}
        />
      )}
    </div>
  );
}

/** PeakNetFP reports no speed for clips shorter than this (API contract). */
export const MIN_SPEED_CLIP_S = 5;

/**
 * Says so when the song was only found because a pitch shift was undone first. That step is
 * AnySpeed's own addition around the network, so the card must not credit it to the paper.
 */
function PitchSearchNote({ result }: { result: EngineResult }) {
  const search = result.pitch_search;
  if (!result.matched || !search || search.chosen_st === 0) return null;
  const plain = !search.plain.matched
    ? "The plain PeakNetFP pass alone found nothing."
    : search.plain.track_id === result.track?.id
      ? "The plain PeakNetFP pass alone found the same song, only just."
      : "The plain PeakNetFP pass alone pointed to a different song, only just.";
  return (
    <p className="mt-3 border-t border-ink/25 pt-3 text-sm" data-testid="pitch-search-note">
      Found by the pitch search: the clip matched once a shift of {formatPitch(search.chosen_st)} was undone (
      {search.tried_st.length} passes). {plain}{" "}
      <span className="text-ink-soft">The search is AnySpeed’s addition around the network; it is not part of the paper.</span>
    </p>
  );
}

export function EngineCard({
  result,
  truth,
  clipDuration,
  delayMs = 0,
}: {
  result: EngineResult;
  truth: { track_id: string; speed: number; pitch_st?: number } | null;
  clipDuration: number;
  delayMs?: number;
}) {
  const meta = ENGINES[result.engine];
  const isPeak = result.engine === "peaknet";
  const outcome = outcomeFor(result, truth);
  const track = result.track;
  const scoreMax = Math.max(result.score, result.threshold) * 1.25 || 1;

  return (
    <article
      className="card flex animate-rise flex-col overflow-hidden"
      style={{ animationDelay: `${delayMs}ms` }}
      aria-label={`${meta.name} engine result`}
    >
      <header
        className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b border-ink px-6 py-4 md:px-8"
        style={{ background: isPeak ? "#6EC6D9" : "#F683B4" }}
      >
        <h3 className="inline-flex items-center gap-2.5 text-2xl font-semibold tracking-tight">
          <span className="grid size-9 place-items-center rounded-full border border-ink bg-paper">
            <EngineGlyph engine={result.engine} size={19} />
          </span>
          {meta.name}
        </h3>
        <p className="text-sm font-medium">{meta.paper}</p>
      </header>

      <div className="flex flex-1 flex-col gap-5 p-6 md:p-8">
        <div className="flex flex-wrap items-center gap-2">
          <StatusPill matched={result.matched} />
          {/* "Not found" is already said by the status pill. */}
          {outcome && outcome !== "not_found" && <OutcomeBadge outcome={outcome} />}
        </div>

        {result.matched && track ? (
          <div>
            <p className="text-[1.7rem] font-semibold leading-tight tracking-tight">{track.title}</p>
            <p className="mt-1 text-lg text-ink-soft">
              {track.artist}
              {track.album ? ` · ${track.album}` : ""}
              {track.genre ? ` · ${track.genre}` : ""}
            </p>
            <TrackLinks track={track} className="mt-3" />
          </div>
        ) : (
          <div>
            <p className="text-[1.7rem] font-semibold leading-tight tracking-tight text-ink-soft">No match</p>
            <p className="mt-1 text-ink-soft">
              {track
                ? `Closest candidate: ${track.title} — ${track.artist}, but its score is below the threshold.`
                : "No candidate came close."}
            </p>
          </div>
        )}

        {/* Speed */}
        {isPeak ? (
          <div className="rounded-2xl border border-ink bg-peaknet-wash p-4">
            <p className="eyebrow text-ink-soft">Detected speed</p>
            {!result.matched ? (
              // The API's estimate describes the closest candidate; without a match it describes nothing.
              <p className="mt-1 text-lg text-ink-soft" data-testid="speed-unmatched">
                No estimate — no song was matched, so there is nothing to measure it against.
              </p>
            ) : result.speed !== null ? (
              <>
                <p className="mt-1 flex flex-wrap items-baseline gap-x-3">
                  <span className="text-5xl font-semibold tracking-tight md:text-6xl" data-testid="detected-speed">
                    {formatSpeed(result.speed)}
                  </span>
                  <span className="text-xl font-medium">{describeSpeed(result.speed)}</span>
                </p>
                {truth && (
                  <p className="num mt-2 text-sm">
                    true speed {formatSpeed(truth.speed)} · off by{" "}
                    {formatPercent(speedError(result.speed, truth.speed), 1)}
                  </p>
                )}
              </>
            ) : clipDuration < MIN_SPEED_CLIP_S ? (
              <p className="mt-1 text-lg" data-testid="speed-too-short">
                Clip too short to estimate speed.{" "}
                <span className="text-ink-soft">PeakNetFP needs at least {MIN_SPEED_CLIP_S} s for that.</span>
              </p>
            ) : (
              <p className="mt-1 text-lg text-ink-soft">No estimate — there was no match line to measure.</p>
            )}
          </div>
        ) : (
          <div className="rounded-2xl border border-dashed border-ink/60 bg-mist p-4">
            <p className="eyebrow text-ink-soft">Detected speed</p>
            <p className="mt-1 text-lg text-ink-soft">
              None — this method assumes the clip plays at 1×.
            </p>
          </div>
        )}

        {/* Pitch offset */}
        {isPeak ? (
          <div className="rounded-2xl border border-ink bg-peaknet-wash p-4">
            <p className="eyebrow text-ink-soft">Detected pitch offset</p>
            {!result.matched ? (
              <p className="mt-1 text-lg text-ink-soft" data-testid="pitch-unmatched">
                No estimate — no song was matched, so there is nothing to measure it against.
              </p>
            ) : result.pitch_st != null ? (
              <>
                <p className="mt-1 flex flex-wrap items-baseline gap-x-3">
                  <span className="text-4xl font-semibold tracking-tight md:text-5xl" data-testid="detected-pitch">
                    {formatPitch(result.pitch_st)}
                  </span>
                  <span className="text-xl font-medium">{describePitch(result.pitch_st)}</span>
                </p>
                {truth && (
                  <p className="num mt-2 text-sm">
                    true pitch {formatPitch(truth.pitch_st ?? 0)} · off by{" "}
                    {Math.abs(result.pitch_st - (truth.pitch_st ?? 0)).toFixed(1)} st
                  </p>
                )}
              </>
            ) : clipDuration < MIN_SPEED_CLIP_S ? (
              <p className="mt-1 text-lg" data-testid="pitch-too-short">
                Clip too short to estimate pitch.{" "}
                <span className="text-ink-soft">It is read along the match line, which needs at least {MIN_SPEED_CLIP_S} s.</span>
              </p>
            ) : (
              <p className="mt-1 text-lg text-ink-soft" data-testid="pitch-unavailable">
                No estimate — there was no match line to read it from, or this API has no pitch profiles loaded.
              </p>
            )}
            <PitchSearchNote result={result} />
          </div>
        ) : (
          <div className="rounded-2xl border border-dashed border-ink/60 bg-mist p-4">
            <p className="eyebrow text-ink-soft">Detected pitch offset</p>
            <p className="mt-1 text-lg text-ink-soft">None — its hashes assume the original pitch.</p>
          </div>
        )}

        {/* Meters */}
        <dl className="grid gap-4">
          <div>
            <div className="mb-1.5 flex items-baseline justify-between gap-3">
              <dt className="font-medium">Confidence</dt>
              <dd className="num text-sm">{formatPercent(result.confidence)}</dd>
            </div>
            <Bar value={result.confidence} color={meta.color} />
          </div>
          <div>
            <div className="mb-1.5 flex items-baseline justify-between gap-3">
              <dt className="font-medium">
                Score <span className="font-normal text-ink-soft">({isPeak ? "mean similarity" : "aligned hashes"})</span>
              </dt>
              <dd className="num text-sm">
                {formatScore(result.score, result.engine)} / needs {formatScore(result.threshold, result.engine)}
              </dd>
            </div>
            <Bar value={result.score / scoreMax} color={meta.color} marker={result.threshold / scoreMax} />
          </div>
        </dl>

        <dl className="grid grid-cols-2 gap-3 text-sm">
          <div className="rounded-xl bg-mist px-3 py-2.5">
            <dt className="text-ink-soft">Engine time</dt>
            <dd className="num text-base font-semibold">{formatMs(result.latency_ms)}</dd>
          </div>
          <div className="rounded-xl bg-mist px-3 py-2.5">
            <dt className="text-ink-soft">Clip starts at</dt>
            <dd className="num text-base font-semibold">
              {result.matched && result.offset_s !== null ? `${formatClock(result.offset_s)} in the song` : "—"}
            </dd>
          </div>
        </dl>

        {result.candidates.length > 0 && (
          <details className="group mt-auto rounded-2xl border border-ink">
            <summary className="flex list-none items-center justify-between gap-3 px-4 py-3 font-medium [&::-webkit-details-marker]:hidden">
              Top candidates ({result.candidates.length})
              <span aria-hidden className="text-xl leading-none transition-transform group-open:rotate-45">
                +
              </span>
            </summary>
            <ol className="border-t border-ink/15 px-4 py-2">
              {result.candidates.map((c, i) => (
                <li key={`${c.track_id}-${i}`} className="flex items-baseline gap-3 py-1.5">
                  <span className="num w-5 flex-none text-sm text-ink-soft">{i + 1}</span>
                  <span className="min-w-0 flex-1">
                    <span className="font-medium">{c.title}</span>
                    <span className="text-ink-soft"> — {c.artist}</span>
                    {truth && c.track_id === truth.track_id && (
                      <span className="ml-2 rounded-full bg-lime px-2 py-0.5 text-xs font-semibold">true song</span>
                    )}
                  </span>
                  <span className="num flex-none text-sm">{formatScore(c.score, result.engine)}</span>
                </li>
              ))}
            </ol>
          </details>
        )}
      </div>
    </article>
  );
}
