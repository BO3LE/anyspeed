"use client";

/**
 * The library as the Studio offers it (contract 1.2): only songs whose licence allows changed versions.
 * Search, pick one, hear its preview clip, and choose the part of it to send.
 *
 * Everything here is served by the Studio on this laptop, so it works without a network.
 */
import { useEffect, useId, useRef, useState } from "react";
import { PauseIcon, PlayIcon, SearchIcon } from "@/components/ui/Icons";
import { formatInt } from "@/lib/format";
import { MAX_PREVIEW_SECONDS, type StudioTrack, type StudioTrackList } from "@/lib/stage/contract";
import { safeLink } from "@/lib/stage/origin";
import { claimPlaybackSession } from "@/lib/stage/playback";
import { STAGE_SOUND } from "@/lib/stage/solo";
import { EXCERPT_STEP_S, MIN_FORM_SECONDS, excerptLabel, littleSinging, searchTracks, singingFirst, trackAudioUrl, type ExcerptWindow } from "@/lib/stage/studio";

/** More than this many results are not listed: the search narrows them down. */
const SHOWN = 40;

export function TrackBrowser({ list, selectedId, onSelect }: { list: StudioTrackList; selectedId: string | null; onSelect: (track: StudioTrack) => void }) {
  const [query, setQuery] = useState("");
  const found = singingFirst(searchTracks(list.tracks, query));
  const instrumentals = list.tracks.filter(littleSinging).length;
  const shown = found.slice(0, SHOWN);
  const leftOut = Math.max(0, list.total - list.eligible);

  return (
    <div className="grid min-w-0 gap-2">
      <label className="relative block">
        <span className="sr-only">Search by song or artist</span>
        <SearchIcon className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-ink-soft" />
        <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by song or artist" className="field pl-12" autoComplete="off" data-testid="track-search" />
      </label>
      <p className="text-sm text-ink-soft" data-testid="track-count">
        <span className="num text-ink">{formatInt(list.eligible)}</span> songs whose licence allows changes
        {instrumentals > 0 && (
          <>
            , those with singing first. <span className="num">{formatInt(instrumentals)}</span> have little or none
          </>
        )}
        .
        {leftOut > 0 && (
          <>
            {" "}
            The other <span className="num">{formatInt(leftOut)}</span> in the library are left out because their licence forbids changes or could not be verified.
          </>
        )}
      </p>
      {found.length === 0 ? (
        <p className="rounded-xl border border-dashed border-ink/50 bg-mist p-4 text-sm text-ink-soft" role="status">
          {list.tracks.length === 0 ? "The Studio has no song that may be changed." : `No song that may be changed matches “${query.trim()}”.`}
        </p>
      ) : (
        <ul className="grid max-h-64 grid-cols-[minmax(0,1fr)] gap-1.5 overflow-y-auto rounded-xl border border-ink bg-mist p-1.5" aria-label="Songs that may be changed" data-testid="track-list">
          {shown.map((track) => {
            const selected = track.id === selectedId;
            return (
              <li key={track.id}>
                <button
                  type="button"
                  aria-pressed={selected}
                  data-track={track.id}
                  onClick={() => onSelect(track)}
                  className={`flex w-full items-center justify-between gap-3 rounded-lg border border-ink px-3 py-2 text-left text-sm transition-colors ${selected ? "bg-ink text-paper" : "bg-paper hover:bg-lime"}`}
                >
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{track.title}</span>
                    <span className={`block truncate ${selected ? "text-paper/75" : "text-ink-soft"}`}>
                      {track.artist ?? "Unknown artist"}
                      {track.genre ? ` · ${track.genre}` : ""}
                    </span>
                  </span>
                  <span className={`num max-w-[45%] flex-none break-words text-right text-xs ${selected ? "text-paper/75" : "text-ink-soft"}`}>
                    {track.license}
                    {littleSinging(track) && <span className="block">little singing</span>}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {found.length > shown.length && (
        <p className="text-sm text-ink-soft" role="status">
          Showing {shown.length} of {formatInt(found.length)} songs. Search to narrow it down.
        </p>
      )}
    </div>
  );
}

/**
 * The chosen song: its preview clip as it is, and the part of it that will be sent.
 * Mount it with `key={track.id}` so that another song starts from a clean player.
 */
export function ExcerptChooser({
  base,
  track,
  window: chosen,
  onStart,
  onLength,
}: {
  /** The Studio's address; the clip is played from there. */
  base: string;
  track: StudioTrack;
  window: ExcerptWindow;
  onStart: (seconds: number) => void;
  onLength: (seconds: number) => void;
}) {
  const ids = useId();
  const audio = useRef<HTMLAudioElement>(null);
  /** Set while "Play this excerpt" is playing: where it stops. Plain playing through the controls has no stop. */
  const stopAt = useRef<number | null>(null);
  const [excerptPlaying, setExcerptPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  const src = trackAudioUrl(base, track);
  const clip = track.duration_s > 0 ? track.duration_s : MAX_PREVIEW_SECONDS;
  const licenseLink = safeLink(track.license_url);
  const longest = Math.max(MIN_FORM_SECONDS, Math.min(MAX_PREVIEW_SECONDS, Math.floor(clip)));

  useEffect(() => {
    const element = audio.current;
    if (!element) return;
    const leave = STAGE_SOUND.join(element);
    return () => {
      leave();
      element.pause();
    };
  }, []);

  // A moved window is a different excerpt: stop the one being heard instead of letting it run past its end.
  useEffect(() => {
    if (stopAt.current !== null) audio.current?.pause();
  }, [chosen.start, chosen.length]);

  const playExcerpt = () => {
    const element = audio.current;
    if (!element) return;
    if (excerptPlaying) {
      element.pause();
      return;
    }
    // Everything up to play() happens inside this click, which is what Safari and iPhones need.
    STAGE_SOUND.quietOthers(element);
    claimPlaybackSession();
    const seek = () => {
      try {
        element.currentTime = chosen.start;
      } catch {
        // A browser that will not take a position yet gets it once the clip's length is known.
      }
    };
    seek();
    if (element.readyState < 1) element.addEventListener("loadedmetadata", seek, { once: true });
    stopAt.current = chosen.end;
    setExcerptPlaying(true);
    element.play().catch(() => {
      stopAt.current = null;
      setExcerptPlaying(false);
    });
  };
  const stopped = () => {
    stopAt.current = null;
    setExcerptPlaying(false);
  };

  return (
    <div className="grid min-w-0 gap-3 rounded-xl border border-ink bg-paper p-3">
      <div className="min-w-0">
        <p className="truncate font-medium">{track.title}</p>
        <p className="text-sm text-ink-soft">
          {track.artist ?? "Unknown artist"} · Licence:{" "}
          {licenseLink ? (
            <a className="link" href={licenseLink} rel="noreferrer" target="_blank">
              {track.license}
            </a>
          ) : (
            track.license
          )}
          , which allows changed versions.
        </p>
      </div>

      <div className="grid gap-1">
        <p className="text-sm font-medium" id={`${ids}-original`}>
          The original, as recorded
        </p>
        {src ? (
          <audio
            ref={audio}
            controls
            preload="none"
            src={src}
            aria-labelledby={`${ids}-original`}
            data-testid="original-preview"
            className="w-full"
            onPause={stopped}
            onEnded={stopped}
            onError={() => {
              stopped();
              setFailed(true);
            }}
            onTimeUpdate={(event) => {
              if (stopAt.current !== null && event.currentTarget.currentTime >= stopAt.current) event.currentTarget.pause();
            }}
          />
        ) : (
          <p className="text-sm text-ink-soft">The Studio gave no preview for this song.</p>
        )}
        {failed && (
          <p role="alert" className="text-sm text-fail">
            The preview could not be played. The Studio can still work from the song.
          </p>
        )}
      </div>

      <div className="grid gap-2">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="text-sm font-medium">The excerpt to send</p>
          <p className="num text-sm" data-testid="excerpt-window">
            {excerptLabel(chosen)} <span className="text-ink-soft">of {excerptLabel({ start: 0, end: clip }).split("–")[1]}</span>
          </p>
        </div>
        {/* The clip from end to end, with the chosen part marked. */}
        <div aria-hidden className="relative h-3 overflow-hidden rounded-full border border-ink bg-mist">
          <div className="absolute inset-y-0 bg-lime" style={{ left: `${(chosen.start / clip) * 100}%`, width: `${(chosen.length / clip) * 100}%` }} />
        </div>
        <label className="grid gap-0.5 text-sm">
          <span className="flex items-baseline justify-between gap-2">
            <span>Starts at</span>
            <span className="num text-ink-soft">{chosen.start.toFixed(1)} s</span>
          </span>
          <input
            type="range"
            min={0}
            max={chosen.maxStart}
            step={EXCERPT_STEP_S}
            value={chosen.start}
            disabled={chosen.maxStart <= 0}
            onChange={(event) => onStart(Number(event.target.value))}
            aria-valuetext={`The excerpt is ${excerptLabel(chosen)}`}
            data-testid="excerpt-start"
            className="h-6 w-full"
          />
        </label>
        <label className="grid gap-0.5 text-sm">
          <span className="flex items-baseline justify-between gap-2">
            <span>
              Length ({MIN_FORM_SECONDS}–{longest} s)
            </span>
            <span className="num text-ink-soft">{chosen.length.toFixed(1)} s</span>
          </span>
          <input
            type="range"
            min={MIN_FORM_SECONDS}
            max={longest}
            step={EXCERPT_STEP_S}
            value={chosen.length}
            onChange={(event) => onLength(Number(event.target.value))}
            aria-valuetext={`${chosen.length} seconds`}
            data-testid="excerpt-length"
            className="h-6 w-full"
          />
        </label>
        <button type="button" className="btn btn-ghost btn-sm self-start justify-self-start" onClick={playExcerpt} disabled={!src || failed} data-testid="play-excerpt" aria-pressed={excerptPlaying}>
          {excerptPlaying ? <PauseIcon size={16} /> : <PlayIcon size={16} />}
          {excerptPlaying ? "Stop the excerpt" : "Play this excerpt"}
        </button>
      </div>
    </div>
  );
}
