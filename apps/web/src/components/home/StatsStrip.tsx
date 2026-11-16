"use client";

import { useStats } from "@/lib/api/hooks";
import { formatCompact, formatInt } from "@/lib/format";
import { ErrorState, Skeleton } from "../ui/States";

/** Live numbers from GET /v1/stats. Shows an error — never placeholder figures — when the API is down. */
export function StatsStrip() {
  const { data, error, isLoading, mutate } = useStats();

  if (error && !data) {
    return (
      <ErrorState
        error={error}
        title="Live numbers are unavailable"
        onRetry={() => void mutate()}
        compact
      />
    );
  }

  const tiles: { label: string; value: string | null; note: string }[] = [
    { label: "Songs in the library", value: data ? formatInt(data.tracks) : null, note: "Free Music Archive tracks" },
    { label: "Audio indexed", value: data ? `${data.hours_indexed.toFixed(1)} h` : null, note: "30-second clips" },
    { label: "Classic hashes", value: data ? formatCompact(data.hashes) : null, note: "(f1, f2, Δt) peak pairs" },
    { label: "PeakNetFP fingerprints", value: data ? formatCompact(data.segments) : null, note: "one per second of audio, every 0.5 s" },
    { label: "Model size", value: data ? formatCompact(data.model_params) : null, note: "trainable parameters" },
    typeof data?.runs_total === "number"
      ? { label: "Searches run", value: formatInt(data.runs_total), note: "since launch" }
      : { label: "Fingerprint size", value: data ? `${data.embedding_dim}-d` : null, note: "numbers per second of audio" },
  ];

  return (
    <dl
      className="on-dark grid grid-cols-2 gap-x-4 gap-y-7 rounded-[2rem] bg-ink p-6 text-paper md:grid-cols-3 md:p-10 lg:grid-cols-6"
      aria-busy={isLoading}
    >
      {tiles.map((t) => (
        <div key={t.label}>
          <dt className="text-sm text-paper/70">{t.label}</dt>
          <dd className="mt-1 text-3xl font-semibold tracking-tight text-lime md:text-4xl">
            {t.value ?? <Skeleton className="h-9 w-20 !bg-paper/20" />}
          </dd>
          <dd className="mt-1 text-xs text-paper/60">{t.note}</dd>
        </div>
      ))}
    </dl>
  );
}
