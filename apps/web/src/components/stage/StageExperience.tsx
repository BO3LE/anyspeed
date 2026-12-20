"use client";

import dynamic from "next/dynamic";
import { useEffect, useEffectEvent, useMemo, useRef, useState, type PointerEvent, type RefObject } from "react";
import useSWRImmutable from "swr/immutable";
import { ErrorState, LoadingBlock } from "@/components/ui/States";
import { formatClock } from "@/lib/format";
import type { PersonaId } from "@/lib/stage/contract";
import { loadStageIndex, loadTracks, type PerformanceTracks, type StagePerformance } from "@/lib/stage/manifest";
import { safeLink } from "@/lib/stage/origin";
import { STAGE_PERSONAS } from "@/lib/stage/personas";
import { startInTap, toggleInTap } from "@/lib/stage/playback";
import { STAGE_SOUND } from "@/lib/stage/solo";
import { STUDIO_URL, performanceOfJob, sameExcerptFor, studioClient } from "@/lib/stage/studio";
import { groupBySource, maqamName, retuningNote, sameExcerptIn, sourceKey, type SourceGroup, variantLabel } from "@/lib/stage/variants";
import { MOUTH_LEAD_S, mouthAt, opennessOf } from "@/lib/stage/visemes";
import { CompareSwitch } from "./CompareSwitch";
import { useOnScreen, usePageVisible, useReducedMotion } from "./hooks";
import { OriginBadge, OriginNote, PerformanceWarnings } from "./OriginBadge";
import { PerformancePlayer } from "./PerformancePlayer";
import { PersonaPicker } from "./PersonaPicker";
import { createStageLive, type CastMember, type StageLive } from "./StageCanvas";
import { StudioPanel } from "./StudioPanel";

// three.js and the models are heavy and browser-only: load them on demand, never on the server.
const StageCanvas = dynamic(() => import("./StageCanvas"), { ssr: false });

interface Show {
  performance: StagePerformance;
  tracks: PerformanceTracks;
}

/** Everything the Stage can play without the Studio: each listed performance with its mouth and expression tracks. */
async function loadShows(): Promise<{ shows: Show[]; failures: string[]; packProblem: string | null }> {
  const index = await loadStageIndex();
  const failures = index.failures.map((failure) => failure.message);
  const loaded = await Promise.all(
    index.performances.map(async (performance): Promise<Show | null> => {
      try {
        return { performance, tracks: await loadTracks(performance) };
      } catch (error) {
        failures.push(error instanceof Error ? error.message : String(error));
        return null;
      }
    }),
  );
  return { shows: loaded.filter((show): show is Show => show !== null), failures, packProblem: index.packProblem };
}

/** The Studio on this laptop, when the site was built with its address. The public site has none. */
const STUDIO = STUDIO_URL ? studioClient(STUDIO_URL) : null;

/** Performances made in the Studio are remembered by id, so that reloading the page brings them back while the Studio still runs. */
const MADE_KEY = "anyspeed.stage.made";
const MADE_LIMIT = 12;

function rememberedIds(): string[] {
  try {
    const stored: unknown = JSON.parse(window.localStorage.getItem(MADE_KEY) ?? "[]");
    return Array.isArray(stored) ? stored.filter((id): id is string => typeof id === "string").slice(0, MADE_LIMIT) : [];
  } catch {
    return [];
  }
}

function remember(ids: string[]): void {
  try {
    window.localStorage.setItem(MADE_KEY, JSON.stringify(ids.slice(0, MADE_LIMIT)));
  } catch {
    // Private windows may refuse storage; the performances then last until the page is reloaded.
  }
}

/** Bring back what the Studio made earlier. Whatever it no longer has is quietly left out. */
async function loadMade(): Promise<Show[]> {
  if (!STUDIO) return [];
  const client = STUDIO;
  const found = await Promise.all(
    rememberedIds().map(async (id): Promise<Show | null> => {
      try {
        const performance = performanceOfJob(client, await client.job(id));
        return { performance, tracks: await loadTracks(performance) };
      } catch {
        return null;
      }
    }),
  );
  return found.filter((show): show is Show => show !== null);
}

const CAST: readonly CastMember[] = STAGE_PERSONAS.map(({ persona, avatar }) => ({ id: persona.id, modelUrl: avatar.model_url, preset: avatar.expression }));
const SINGERS = STAGE_PERSONAS.map(({ persona }) => persona);

/** What a song with a single version says under its title. */
const maqamLine = (performance: StagePerformance, style: string) => (performance.maqam_id ? `Maqam ${maqamName(performance.maqam_id)}` : style);

export function StageExperience() {
  const { data, error, isLoading, mutate } = useSWRImmutable("stage:shows", loadShows);
  const [personaId, setPersonaId] = useState<PersonaId>(STAGE_PERSONAS[0].persona.id);
  const [chosen, setChosen] = useState<Partial<Record<PersonaId, string>>>({});
  const [made, setMade] = useState<Show[]>([]);
  const [playing, setPlaying] = useState(false);
  /** The id of the performance whose original excerpt is being heard, for comparison. */
  const [originalOf, setOriginalOf] = useState<string | null>(null);
  /** With the Studio: the performance the presenter made or chose last. It is the song that follows them from persona to persona. */
  const [focus, setFocus] = useState<StagePerformance | null>(null);
  const [canvas, setCanvas] = useState<"loading" | "ready" | "failed">("loading");

  const stage = useRef<HTMLDivElement>(null);
  const live = useRef<StageLive>(null);
  if (live.current === null) live.current = createStageLive();
  const reducedMotion = useReducedMotion();
  const pageVisible = usePageVisible();
  const onScreen = useOnScreen(stage);
  const visible = pageVisible && onScreen;

  const { persona, avatar } = STAGE_PERSONAS.find((p) => p.persona.id === personaId) ?? STAGE_PERSONAS[0];
  // Newest Studio performances first, then what came with the site.
  const everything = useMemo(() => [...made, ...(data?.shows ?? [])], [made, data]);
  /** One persona's performances as songs with their versions, and the one that is selected. */
  const stageFor = (id: PersonaId, chosenId: string | undefined = chosen[id]) => {
    const mine = everything.filter((entry) => entry.performance.persona_id === id);
    const songs = groupBySource(mine.map((entry) => entry.performance));
    const current = mine.find((entry) => entry.performance.id === chosenId) ?? mine.find((entry) => entry.performance.id === songs[0]?.variants[0].id) ?? null;
    return { mine, songs, current };
  };
  const { mine: shows, songs, current: show } = stageFor(personaId);
  const song = show ? (songs.find((group) => group.key === sourceKey(show.performance)) ?? null) : null;
  const originalPlaying = show !== null && originalOf === show.performance.id;
  /** What another persona has of the song in focus and this one has not: the Studio panel offers to generate it. */
  const carry =
    STUDIO && focus && focus.persona_id !== personaId && sameExcerptFor(focus, personaId) !== null && sameExcerptIn(shows.map((entry) => entry.performance), focus).exact === null
      ? focus
      : null;

  // The performance's player joins the page's other sounds (the original excerpt, the song preview): one at a time.
  useEffect(() => {
    const audio = live.current!.audio;
    return audio ? STAGE_SOUND.join(audio) : undefined;
  }, []);

  // Bring back what the Studio made before this page was reloaded.
  useEffect(() => {
    let cancelled = false;
    void loadMade().then((found) => {
      if (!cancelled && found.length > 0) setMade((now) => [...now, ...found.filter((entry) => !now.some((other) => other.performance.id === entry.performance.id))]);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // Hand the canvas what it reads each frame, then ask it for a frame so a paused stage also updates.
  useEffect(() => {
    const state = live.current!;
    state.playing = playing;
    state.visemes = show?.tracks.visemes ?? null;
    state.expression = show?.tracks.expression ?? null;
    state.visible = visible;
    state.reducedMotion = reducedMotion;
    if (reducedMotion) state.look = [0, 0];
    state.redraw?.();
  }, [playing, show, visible, reducedMotion]);

  // With ?debug in the address, the numbers the canvas draws from can be read in the console, to measure timing.
  useEffect(() => {
    if (!new URLSearchParams(window.location.search).has("debug")) return;
    const target = window as unknown as { __anyspeedStage?: unknown };
    target.__anyspeedStage = { live: live.current, mouthAt, opennessOf, MOUTH_LEAD_S };
    return () => {
      delete target.__anyspeedStage;
    };
  }, []);

  /*
   * Every handler below that starts sound does so before it returns (startInTap), on the one <audio>
   * element the page keeps: that is what Safari and iPhones need. See lib/stage/playback.ts.
   */
  const pickPersona = (id: PersonaId) => {
    if (id === personaId) return;
    live.current!.pendingSwitch = { to: id, at: performance.now() };
    const audio = live.current!.audio;
    const theirs = stageFor(id);
    // With the Studio the song in focus follows the presenter: the new persona's version of it, when there is one.
    const reference = STUDIO ? (focus ?? show?.performance ?? null) : null;
    const same = reference ? sameExcerptIn(theirs.mine.map((entry) => entry.performance), reference).any : null;
    const next = same ?? theirs.current?.performance ?? null;
    // A persona that steps in mid-song carries on singing; in the same excerpt, from the same place.
    if (audio && playing && next) {
      const position = audio.currentTime;
      void startInTap(audio, { src: next.audio_src, at: same && position < same.duration_s - 1 ? position : undefined });
    } else audio?.pause();
    if (reference) setFocus(reference);
    if (same) setChosen((before) => ({ ...before, [id]: same.id }));
    setPersonaId(id);
  };
  const pickPerformance = (target: StagePerformance, at?: number) => {
    if (target.id === show?.performance.id) return;
    const audio = live.current!.audio;
    if (audio) void startInTap(audio, { src: target.audio_src, at });
    setChosen((before) => ({ ...before, [target.persona_id]: target.id }));
    setFocus(target);
  };
  /** Another song: its version in the maqam being heard now when it has one, otherwise its first. */
  const pickSong = (group: SourceGroup<StagePerformance>) => {
    if (group.key === song?.key) return;
    pickPerformance(group.variants.find((variant) => variant.maqam_id === show?.performance.maqam_id) ?? group.variants[0]);
  };
  /** Another version of the same excerpt carries on from the same place, so the two can be compared by ear. */
  const pickVariant = (variant: StagePerformance) => {
    const position = live.current!.audio?.currentTime ?? 0;
    pickPerformance(variant, position < variant.duration_s - 1 ? position : 0);
  };
  const toggle = () => {
    const audio = live.current!.audio;
    if (audio && show) void toggleInTap(audio);
  };
  /** The Studio finished a performance: keep it, select it, and try to play it (a browser may want a tap first). */
  const onMade = async (performance: StagePerformance) => {
    let tracks: PerformanceTracks;
    try {
      tracks = await loadTracks(performance);
    } catch (problem) {
      console.warn("Stage: the new performance's tracks could not be read:", problem);
      return;
    }
    setMade((now) => {
      const next = [{ performance, tracks }, ...now.filter((entry) => entry.performance.id !== performance.id)];
      remember(next.map((entry) => entry.performance.id));
      return next;
    });
    if (performance.persona_id !== personaId) live.current!.pendingSwitch = { to: performance.persona_id, at: window.performance.now() };
    setPersonaId(performance.persona_id);
    setChosen((before) => ({ ...before, [performance.persona_id]: performance.id }));
    setFocus(performance);
    const audio = live.current!.audio;
    if (audio) void startInTap(audio, { src: performance.audio_src });
  };
  const seekBy = (seconds: number) => {
    const audio = live.current!.audio;
    if (!audio || !show) return;
    audio.currentTime = Math.min(show.performance.duration_s, Math.max(0, audio.currentTime + seconds));
    live.current!.redraw?.();
  };

  // Page-wide keys: a digit chooses a persona by its place in the cast, Space or K plays and pauses, the arrows seek.
  const onKey = useEffectEvent((event: KeyboardEvent) => {
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
    const target = event.target instanceof HTMLElement ? event.target : null;
    const tag = target?.tagName ?? "";
    const range = tag === "INPUT" && (target as HTMLInputElement).type === "range";
    // A focused <audio controls> has keys of its own (the song preview in the Studio panel).
    if (target?.isContentEditable || tag === "TEXTAREA" || tag === "SELECT" || tag === "AUDIO" || (tag === "INPUT" && !range)) return;
    const number = Number(event.key);
    if (event.key.length === 1 && Number.isInteger(number) && number >= 1 && number <= STAGE_PERSONAS.length) {
      event.preventDefault();
      pickPersona(STAGE_PERSONAS[number - 1].persona.id);
    } else if (event.key === "k" || event.key === "K" || (event.key === " " && tag !== "BUTTON" && tag !== "A" && !range)) {
      event.preventDefault();
      toggle();
    } else if ((event.key === "ArrowLeft" || event.key === "ArrowRight") && !range && target?.getAttribute("role") !== "radio") {
      event.preventDefault();
      seekBy(event.key === "ArrowLeft" ? -2 : 2);
    }
  });
  useEffect(() => {
    const listener = (event: KeyboardEvent) => onKey(event);
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, []);

  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (reducedMotion) return;
    const box = event.currentTarget.getBoundingClientRect();
    live.current!.look = [((event.clientX - box.left) / box.width) * 2 - 1, ((event.clientY - box.top) / box.height) * 2 - 1];
    live.current!.redraw?.();
  };
  const onPointerLeave = () => {
    live.current!.look = [0, 0];
    live.current!.redraw?.();
  };

  const licenseLink = safeLink(show?.performance.source.license_url);

  /* The parts of the right-hand column. With the Studio connected they are laid out so that generating comes
     right after the stage; without it the page is as it always was. The player is in the same place either
     way for the whole life of the page: its <audio> element must never be remounted (lib/stage/playback.ts). */
  const status = (
    <>
          {isLoading && <LoadingBlock label="Loading the performances…" />}
          {error !== undefined && <ErrorState error={error} onRetry={() => void mutate()} title="The performances could not be loaded" compact />}
          {data && shows.length === 0 && (
            <p className="text-ink-soft">
              There is no performance for {persona.name} yet{STUDIO ? ". Generate one below." : "."}
            </p>
          )}
    </>
  );
  const songList =
    song && show ? (
              <ul className="flex flex-col gap-2" aria-label="Songs">
                {songs.map((group) => {
                  const current = group.key === song.key;
                  const first = group.variants[0];
                  return (
                    <li key={group.key}>
                      <button
                        type="button"
                        aria-pressed={current}
                        onClick={() => pickSong(group)}
                        className={`flex w-full items-center justify-between gap-3 rounded-xl border border-ink px-3.5 py-2.5 text-left transition-colors ${
                          current ? "bg-lime" : "bg-paper hover:bg-mist"
                        }`}
                      >
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{group.title}</span>
                          <span className="block truncate text-sm text-ink-soft">
                            {group.variants.length === 1 ? maqamLine(first, persona.style) : `${group.variants.length} versions`}
                            {group.artist ? ` · ${group.artist}` : ""}
                          </span>
                        </span>
                        <span className="num flex-none text-sm text-ink-soft">{formatClock(first.duration_s)}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
    ) : null;
  const versions =
    song && show ? (
              <div role="group" aria-label="Maqam" data-testid="maqam-picker" className="flex flex-col gap-2">
                <p className="eyebrow text-ink-soft">Maqam</p>
                <div className="flex flex-wrap gap-2">
                  {song.variants.map((variant) => {
                    const current = variant.id === show.performance.id;
                    return (
                      <button
                        key={variant.id}
                        type="button"
                        aria-pressed={current}
                        data-maqam={variant.maqam_id ?? "none"}
                        onClick={() => pickVariant(variant)}
                        className={`rounded-xl border border-ink px-3 py-1.5 text-sm transition-colors ${current ? "bg-ink text-paper" : "bg-paper hover:bg-mist"}`}
                      >
                        {variantLabel(variant, song)}
                      </button>
                    );
                  })}
                </div>
                {song.variants.length === 1 && (
                  <p className="text-sm text-ink-soft">
                    This excerpt exists in one version{STUDIO ? ". Generate another maqam of it below." : "."}
                  </p>
                )}
                {retuningNote(show.performance) && (
                  <p className="text-sm text-ink-soft" data-testid="retuning-note">
                    {retuningNote(show.performance)}
                  </p>
                )}
              </div>
    ) : null;
  const playerBlock = (
    <div className={show ? "mt-4 flex flex-col gap-4" : undefined}>
            <PerformancePlayer
              performance={show?.performance ?? null}
              onElement={(element) => {
                live.current!.audio = element;
              }}
              onPlayingChange={setPlaying}
              onSeek={() => live.current!.redraw?.()}
            />
      {show?.performance.original_src && (
        <CompareSwitch
          key={show.performance.id}
          personaName={persona.name}
          title={show.performance.source.title}
          originalSrc={show.performance.original_src}
          durationS={show.performance.duration_s}
          stageAudio={() => live.current!.audio}
          stagePlaying={playing}
          onOriginalPlaying={(now) => setOriginalOf((before) => (now ? show.performance.id : before === show.performance.id ? null : before))}
        />
      )}
            {show && (
              <div className="flex flex-col gap-1.5 border-t border-line pt-3" data-testid="performance-credits">
                <div className="flex flex-wrap items-center gap-2">
                  <OriginBadge performance={show.performance} />
                  <OriginNote performance={show.performance} />
                </div>
                <PerformanceWarnings performance={show.performance} />
                <p className="text-sm text-ink-soft">
                  Source: {show.performance.source.title}
                  {show.performance.source.artist ? `, ${show.performance.source.artist}` : ""}
                  {show.performance.source.kind === "library" ? ` (${formatClock(show.performance.source.start_s)}–${formatClock(show.performance.source.start_s + show.performance.source.duration_s)} of its preview clip)` : ""}
                  . Licence:{" "}
                  {licenseLink ? (
                    <a className="link" href={licenseLink} rel="noreferrer">
                      {show.performance.source.license}
                    </a>
                  ) : (
                    show.performance.source.license
                  )}
                  .
                </p>
              </div>
            )}
    </div>
  );
  const notes = (
    <>
          {data && data.failures.length > 0 && (
            <p role="alert" className="mt-3 text-sm text-fail">
              {data.failures.length === 1 ? "One performance" : `${data.failures.length} performances`} could not be read and {data.failures.length === 1 ? "is" : "are"} left out.
            </p>
          )}
          {data?.packProblem && (
            <p role="status" data-testid="pack-problem" className="mt-3 text-sm text-ink-soft">
              {data.packProblem} These are the samples that come with the site.
            </p>
          )}
    </>
  );


  return (
    <div className="container-page grid gap-6 pb-16 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,0.8fr)] lg:items-start">
      <section
        ref={stage}
        aria-label={`${persona.name} on stage`}
        data-stage
        data-persona={personaId}
        data-canvas={canvas}
        onPointerMove={onPointerMove}
        onPointerLeave={onPointerLeave}
        className="on-dark relative isolate aspect-[4/5] overflow-hidden rounded-[2rem] border border-ink bg-ink text-paper shadow-hard sm:aspect-[5/4] lg:sticky lg:top-[88px] lg:aspect-auto lg:h-[min(44rem,calc(100vh-7rem))]"
      >
        {/* One backdrop per persona, cross-faded, so the stage changes colour with the cast. */}
        {STAGE_PERSONAS.map((p) => (
          <div
            key={p.persona.id}
            aria-hidden
            className="absolute inset-0 -z-10 transition-opacity duration-500"
            style={{
              opacity: p.persona.id === personaId ? 1 : 0,
              background: `radial-gradient(90% 70% at 50% 34%, ${p.avatar.colors.glow}66 0%, ${p.avatar.colors.accent}73 26%, ${p.avatar.colors.backdrop} 62%, #191a23 100%)`,
            }}
          />
        ))}

        <div role="img" aria-label={`${avatar.description}${playing ? " Singing." : originalPlaying ? " Resting while the original plays." : ""}`} className="absolute inset-0">
          {canvas !== "failed" && (
            <StageCanvas
              cast={CAST}
              activeId={personaId}
              liveRef={live as RefObject<StageLive>}
              glow={avatar.colors.glow}
              onReady={() => {
                setCanvas("ready");
                if (stage.current) stage.current.dataset.readyMs = String(Math.round(performance.now()));
              }}
              onSwitched={(milliseconds) => {
                if (stage.current) stage.current.dataset.switchMs = milliseconds.toFixed(1);
              }}
              onError={(problem) => {
                console.warn("Stage: 3D is not available:", problem.message);
                queueMicrotask(() => setCanvas("failed"));
              }}
            />
          )}
        </div>
        {/* In front of the character: the chest fades into the stage floor, so the name stays readable on any costume. */}
        <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-[42%] bg-gradient-to-t from-ink from-[18%] via-ink/75 via-[52%] to-transparent" />
        {canvas === "loading" && (
          <p role="status" className="absolute inset-0 grid place-items-center text-paper/80">
            Loading the cast…
          </p>
        )}
        {canvas === "failed" && (
          <div className="absolute inset-0 grid place-items-center p-8 text-center">
            <p className="max-w-sm text-paper/85">
              3D is not available in this browser, so the avatar cannot be shown. {avatar.description} The audio below still plays.
            </p>
          </div>
        )}

        <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-3 p-4 md:p-5">
          {show ? <OriginBadge performance={show.performance} /> : <span />}
          <span
            role="status"
            className={`num inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold tracking-widest ${
              playing ? "border-ink bg-lime text-ink" : "border-paper/40 bg-ink/40 text-paper"
            }`}
          >
            <span aria-hidden className={`size-2 rounded-full ${playing ? "animate-pulse bg-ink" : "bg-paper/50"}`} />
            {playing ? "SINGING" : originalPlaying ? "ORIGINAL PLAYING" : "RESTING"}
          </span>
        </div>
        <div className="pointer-events-none absolute inset-x-0 bottom-0 flex items-end justify-between gap-4 p-5 md:p-7">
          <div>
            <p className="eyebrow text-paper/70">{persona.style}</p>
            <h2 className="text-4xl font-medium leading-none tracking-tight md:text-6xl">{persona.name}</h2>
            <p className="mt-2 text-sm text-paper/75">An invented character · {persona.voice_brief} voice</p>
          </div>
          <p className="eyebrow hidden text-right text-paper/60 sm:block">
            1–{Math.min(STAGE_PERSONAS.length, 9)} persona
            <br />
            space play · ← → seek
          </p>
        </div>
      </section>

      <div className="flex min-w-0 flex-col gap-6">
        <section aria-label="Choose a persona" className="card p-5 md:p-6">
          <p className="eyebrow mb-3 text-ink-soft">The cast</p>
          <PersonaPicker personas={STAGE_PERSONAS} activeId={personaId} onPick={pickPersona} />
        </section>

        {STUDIO ? (
          <>
            <section id="on-stage" tabIndex={-1} aria-label="Performance" className="card scroll-mt-[88px] p-5 md:p-6">
              <p className="eyebrow mb-3 text-ink-soft">On stage · {persona.name}</p>
              {status}
              {versions}
              {playerBlock}
            </section>

            <StudioPanel client={STUDIO} persona={persona} cast={SINGERS} onPickPersona={pickPersona} onMade={(performance) => void onMade(performance)} carry={carry} />

            <section aria-label="More performances" className="card p-5 md:p-6" data-testid="more-performances">
              <p className="eyebrow mb-3 text-ink-soft">{persona.name}&rsquo;s performances</p>
              {songList ?? <p className="text-ink-soft">Nothing yet. What is generated above is kept here.</p>}
              {notes}
            </section>
          </>
        ) : (
          <section aria-label="Performance" className="card p-5 md:p-6">
            <p className="eyebrow mb-3 text-ink-soft">{persona.name}&rsquo;s performances</p>
            {status}
            {song && show && (
              <div className="flex flex-col gap-4">
                {songList}
                {versions}
              </div>
            )}
            {playerBlock}
            {notes}
          </section>
        )}

        <section aria-label="How the stage works" className="card-flat bg-mist p-5 text-sm leading-relaxed text-ink-soft">
          <p>
            The mouth is driven by a track of mouth shapes read against the audio clock, so it stays with the sound at any playback
            position. Brows, eyes and head follow the loudness and the melody, each persona in its own way.
            {reducedMotion ? " Your system asks for reduced motion: the head stays still and changes are not animated." : ""}
          </p>
        </section>
      </div>
    </div>
  );
}
