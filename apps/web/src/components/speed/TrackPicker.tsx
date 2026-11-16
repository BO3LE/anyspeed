"use client";

import { useState } from "react";
import { useTracks } from "@/lib/api/hooks";
import type { Track } from "@/lib/api/types";
import { useDebounced } from "@/lib/useDebounced";
import { SearchIcon } from "../ui/Icons";
import { ErrorState, Skeleton } from "../ui/States";

/** Search the library and choose one song. Songs without preview audio cannot be stretched. */
export function TrackPicker({
  selectedId,
  onSelect,
}: {
  selectedId: string | null;
  onSelect: (track: Track) => void;
}) {
  const [query, setQuery] = useState("");
  const q = useDebounced(query.trim(), 250);
  const { data, error, isLoading, mutate } = useTracks({ q: q || undefined, limit: 6 });
  const noneHaveAudio = !!data && data.items.length > 0 && data.items.every((t) => !t.audio_url);

  return (
    <div className="grid gap-3">
      <label className="relative block">
        <span className="sr-only">Search the library by title or artist</span>
        <SearchIcon className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-ink-soft" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search title or artist"
          className="field pl-12"
          autoComplete="off"
        />
      </label>

      {error && !data ? (
        <ErrorState error={error} onRetry={() => void mutate()} compact />
      ) : isLoading && !data ? (
        <div className="grid gap-2" role="status" aria-label="Loading songs">
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-[58px]" />
          ))}
        </div>
      ) : data && data.items.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-ink/50 bg-mist p-5 text-ink-soft">
          {q ? `No song in the library matches “${q}”.` : "The library is empty."}
        </p>
      ) : (
        <>
          {noneHaveAudio && (
            <p className="rounded-xl border border-ink bg-peaknet-wash px-4 py-3 text-sm" data-testid="no-previews">
              Preview audio is not available for these songs yet. The Speed Lab needs a song&rsquo;s preview to
              stretch it, so nothing can be picked here for now.
            </p>
          )}
          <ul className={`grid gap-2 ${isLoading ? "opacity-60" : ""}`} aria-label="Songs">
            {data?.items.map((t) => {
              const selected = t.id === selectedId;
              const playable = !!t.audio_url;
              return (
                <li key={t.id}>
                  <button
                    type="button"
                    disabled={!playable}
                    aria-pressed={selected}
                    onClick={() => onSelect(t)}
                    className={`flex w-full items-center justify-between gap-3 rounded-2xl border border-ink px-4 py-2.5 text-left transition-colors ${
                      selected ? "bg-ink text-paper" : playable ? "bg-paper hover:bg-lime" : "bg-mist text-ink-soft"
                    }`}
                  >
                    <span className="min-w-0">
                      <span className="block truncate font-semibold">{t.title}</span>
                      <span className={`block truncate text-sm ${selected ? "text-paper/75" : "text-ink-soft"}`}>
                        {t.artist}
                        {t.genre ? ` · ${t.genre}` : ""}
                      </span>
                    </span>
                    <span className="num flex-none text-xs">
                      {selected ? "selected" : playable ? "pick" : "no preview yet"}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
          {data && data.total > data.items.length && (
            <p className="text-sm text-ink-soft">
              Showing {data.items.length} of {data.total} songs — search to narrow it down.
            </p>
          )}
        </>
      )}
    </div>
  );
}
