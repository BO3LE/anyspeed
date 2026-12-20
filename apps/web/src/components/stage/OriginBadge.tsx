import type { Performance } from "@/lib/stage/contract";
import { describeOrigin, warningsOf } from "@/lib/stage/origin";

const TONE: Record<string, string> = {
  live: "bg-lime text-ink",
  cached: "bg-paper text-ink",
  local: "bg-mist text-ink",
  mock: "bg-[repeating-linear-gradient(135deg,#191a23_0_10px,#2b2c38_10px_20px)] text-lime",
};

/** Says where a performance's voice came from. Always shown with a performance, never optional. */
export function OriginBadge({ performance, className = "" }: { performance: Pick<Performance, "origin" | "provider" | "attribution">; className?: string }) {
  const note = describeOrigin(performance);
  return (
    <span
      data-testid="origin-badge"
      data-origin={note.origin}
      title={note.text}
      className={`num inline-flex items-center gap-2 rounded-full border border-ink px-3 py-1 text-xs font-bold tracking-widest ${TONE[note.origin]} ${className}`}
    >
      <span aria-hidden className={`size-2 rounded-full ${note.converted ? "bg-ink" : "bg-lime"}`} />
      {note.label}
      <span className="sr-only">: {note.text}</span>
    </span>
  );
}

/** The badge's meaning in words, and the credit line when one is owed. */
export function OriginNote({ performance }: { performance: Pick<Performance, "origin" | "provider" | "attribution"> }) {
  const note = describeOrigin(performance);
  return (
    <p className="text-sm text-ink-soft">
      {note.text}
      {note.attribution && <span className="num ml-2 text-ink">{note.attribution}</span>}
    </p>
  );
}

/**
 * What the performance could not do as asked, in the studio's own words: a fall-back to a local voice,
 * a step that was skipped. Shown next to the origin badge; renders nothing when there are no warnings.
 */
export function PerformanceWarnings({ performance }: { performance: Pick<Performance, "warnings"> }) {
  const warnings = warningsOf(performance);
  if (warnings.length === 0) return null;
  return (
    <ul
      data-testid="performance-warnings"
      aria-label="Notes on this performance"
      className="flex flex-col gap-1 rounded-xl border border-ink bg-mist px-3 py-2 text-sm text-ink"
    >
      {warnings.map((warning) => (
        <li key={warning} className="flex min-w-0 gap-2">
          <span aria-hidden className="num font-bold">
            !
          </span>
          <span className="min-w-0 break-words">{warning}</span>
        </li>
      ))}
    </ul>
  );
}
