import type { Performance } from "@/lib/stage/contract";
import { describeOrigin } from "@/lib/stage/origin";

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
