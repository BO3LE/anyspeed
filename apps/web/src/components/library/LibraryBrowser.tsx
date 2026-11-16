"use client";

import Link from "next/link";
import { useState } from "react";
import { useTracks } from "@/lib/api/hooks";
import type { Track } from "@/lib/api/types";
import { formatClock, formatInt } from "@/lib/format";
import { useDebounced } from "@/lib/useDebounced";
import { TrackLinks } from "../result/EngineCard";
import { DialIcon, PauseIcon, PlayIcon, SearchIcon } from "../ui/Icons";
import { EmptyState, ErrorState, Skeleton, Spinner } from "../ui/States";
import { usePreview, type PreviewState } from "./usePreview";

const PAGE_SIZE = 24;

function TrackCard({
  track,
  preview,
  onToggle,
}: {
  track: Track;
  preview: PreviewState;
  onToggle: (id: string, url: string) => void;
}) {
  const active = preview.activeId === track.id;
  const playing = active && preview.status === "playing";
  const loading = active && preview.status === "loading";
  const failed = active && preview.status === "error";

  return (
    <li className="card lift flex flex-col gap-4 p-5">
      <div className="flex items-start gap-4">
        {track.audio_url ? (
          <button
            type="button"
            onClick={() => onToggle(track.id, track.audio_url as string)}
            aria-pressed={playing}
            className={`relative grid size-14 flex-none place-items-center rounded-full border border-ink shadow-hard-sm transition-transform hover:-translate-y-0.5 active:translate-y-0.5 ${
              playing ? "bg-ink text-lime" : "bg-lime"
            }`}
          >
            {loading ? <Spinner size={22} /> : playing ? <PauseIcon size={24} /> : <PlayIcon size={24} />}
            <span className="sr-only">
              {playing ? "Stop" : "Play"} preview of {track.title} by {track.artist}
            </span>
          </button>
        ) : (
          <span
            className="grid size-14 flex-none place-items-center rounded-full border border-dashed border-ink/50 bg-mist text-ink-soft"
            title="Preview not available yet"
          >
            <PlayIcon size={22} className="opacity-40" />
            <span className="sr-only">Preview not available yet</span>
          </span>
        )}
        <div className="min-w-0 flex-1">
          <h3 className="text-xl font-semibold leading-tight [overflow-wrap:anywhere]">{track.title}</h3>
          <p className="mt-0.5 text-ink-soft [overflow-wrap:anywhere]">
            {track.artist}
            {track.album ? ` · ${track.album}` : ""}
          </p>
        </div>
      </div>

      {/* Preview progress */}
      <div className="h-1.5 overflow-hidden rounded-full bg-mist" aria-hidden>
        <div className="h-full rounded-full bg-ink" style={{ width: `${active ? preview.progress * 100 : 0}%` }} />
      </div>

      <div className="flex flex-wrap items-center gap-2 text-sm">
        {track.genre && <span className="rounded-full border border-ink bg-mist px-2.5 py-0.5">{track.genre}</span>}
        <span className="num rounded-full border border-ink/30 px-2.5 py-0.5">{formatClock(track.duration_s)}</span>
        <span className="num text-ink-soft">#{track.id}</span>
      </div>

      {!track.audio_url && <p className="text-sm text-ink-soft">Preview not available yet.</p>}
      {failed && (
        <p role="alert" className="text-sm font-medium">
          The preview could not be played.
        </p>
      )}

      <TrackLinks track={track} />

      <div className="mt-auto pt-1">
        {track.audio_url ? (
          <Link href={`/speed-lab?track=${encodeURIComponent(track.id)}`} className="btn btn-ghost btn-sm">
            <DialIcon size={18} /> Open in Speed Lab
          </Link>
        ) : (
          <span className="btn btn-ghost btn-sm cursor-not-allowed opacity-50" aria-disabled="true" title="The Speed Lab needs preview audio">
            <DialIcon size={18} /> Speed Lab needs a preview
          </span>
        )}
      </div>
    </li>
  );
}

function Pagination({ page, pages, onChange }: { page: number; pages: number; onChange: (p: number) => void }) {
  if (pages <= 1) return null;
  const numbers: (number | "gap")[] = [];
  for (let p = 0; p < pages; p++) {
    if (p === 0 || p === pages - 1 || Math.abs(p - page) <= 1) numbers.push(p);
    else if (numbers[numbers.length - 1] !== "gap") numbers.push("gap");
  }
  return (
    <nav aria-label="Library pages" className="mt-8 flex flex-wrap items-center justify-center gap-2">
      <button type="button" className="btn btn-ghost btn-sm" disabled={page === 0} onClick={() => onChange(page - 1)}>
        Previous
      </button>
      {numbers.map((n, i) =>
        n === "gap" ? (
          <span key={`gap-${i}`} className="px-1 text-ink-soft" aria-hidden>
            …
          </span>
        ) : (
          <button
            key={n}
            type="button"
            aria-current={n === page ? "page" : undefined}
            aria-label={`Page ${n + 1}`}
            onClick={() => onChange(n)}
            className={`num grid size-10 place-items-center rounded-xl border border-ink text-sm font-medium ${
              n === page ? "bg-ink text-paper" : "bg-paper hover:bg-lime"
            }`}
          >
            {n + 1}
          </button>
        ),
      )}
      <button type="button" className="btn btn-ghost btn-sm" disabled={page >= pages - 1} onClick={() => onChange(page + 1)}>
        Next
      </button>
    </nav>
  );
}

export function LibraryBrowser() {
  const [query, setQuery] = useState("");
  const [genre, setGenre] = useState("");
  const [page, setPage] = useState(0);
  const q = useDebounced(query.trim(), 250);
  const { data, error, isLoading, isValidating, mutate } = useTracks({
    q: q || undefined,
    genre: genre || undefined,
    limit: PAGE_SIZE,
    offset: page * PAGE_SIZE,
  });
  const { state: preview, toggle, stop } = usePreview();

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const goTo = (p: number) => {
    stop();
    setPage(p);
    document.getElementById("library-top")?.scrollIntoView({ block: "start" });
  };
  const filtered = !!q || !!genre;

  return (
    <div id="library-top" className="container-page scroll-mt-24">
      {/* One filter row scoping the whole list */}
      <div className="mb-6 grid gap-3 md:grid-cols-[minmax(0,1fr)_260px]">
        <label className="relative block">
          <span className="sr-only">Search by title or artist</span>
          <SearchIcon className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-ink-soft" />
          <input
            type="search"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(0);
            }}
            placeholder="Search by title or artist"
            className="field pl-12"
            autoComplete="off"
          />
        </label>
        <label className="relative block">
          <span className="sr-only">Filter by genre</span>
          <select
            value={genre}
            onChange={(e) => {
              setGenre(e.target.value);
              setPage(0);
            }}
            className="field appearance-none pr-11"
          >
            <option value="">All genres</option>
            {(data?.genres ?? []).map((g) => (
              <option key={g} value={g}>
                {g}
              </option>
            ))}
          </select>
          <svg
            aria-hidden
            width="14"
            height="9"
            viewBox="0 0 14 9"
            className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2"
          >
            <path d="M1 1l6 6 6-6" fill="none" stroke="#191A23" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </label>
      </div>

      <p role="status" className="mb-4 flex min-h-6 items-center gap-2 text-ink-soft">
        {data ? (
          <>
            <span>
              <strong className="num text-ink">{formatInt(data.total)}</strong> {data.total === 1 ? "song" : "songs"}
              {filtered ? " match" : " in the library"}
              {pages > 1 ? ` · page ${page + 1} of ${pages}` : ""}
            </span>
            {isValidating && <Spinner size={16} />}
          </>
        ) : isLoading ? (
          "Loading the library…"
        ) : null}
      </p>

      {error && !data ? (
        <ErrorState error={error} onRetry={() => void mutate()} />
      ) : !data ? (
        <ul className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3" aria-hidden>
          {Array.from({ length: 6 }, (_, i) => (
            <li key={i} className="card p-5">
              <div className="flex gap-4">
                <Skeleton className="size-14 !rounded-full" />
                <div className="flex-1">
                  <Skeleton className="h-6 w-3/4" />
                  <Skeleton className="mt-2 h-4 w-1/2" />
                </div>
              </div>
              <Skeleton className="mt-6 h-4 w-2/3" />
              <Skeleton className="mt-3 h-9 w-44" />
            </li>
          ))}
        </ul>
      ) : data.items.length === 0 ? (
        <EmptyState
          title={filtered ? "No songs match" : "The library is empty"}
          action={
            filtered ? (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => {
                  setQuery("");
                  setGenre("");
                  setPage(0);
                }}
              >
                Clear search and filter
              </button>
            ) : undefined
          }
        >
          {filtered
            ? "Try a different spelling or another genre."
            : "No songs have been indexed yet."}
        </EmptyState>
      ) : (
        <>
          <ul className={`grid gap-5 sm:grid-cols-2 xl:grid-cols-3 ${isValidating && !isLoading ? "opacity-70" : ""}`}>
            {data.items.map((t) => (
              <TrackCard key={t.id} track={t} preview={preview} onToggle={toggle} />
            ))}
          </ul>
          <Pagination page={Math.min(page, pages - 1)} pages={pages} onChange={goTo} />
        </>
      )}
    </div>
  );
}
