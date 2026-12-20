"use client";

/**
 * The presenter's panel: ask the Studio on this laptop for a new performance.
 *
 * In the order it is used: search the songs that may be changed, pick one, hear the original, choose the
 * excerpt, choose who sings and in which maqam, then Generate.
 *
 * It is only on the page when the site was built with the Studio's address (NEXT_PUBLIC_STUDIO_URL),
 * which the public site never is. Nothing here can spend ElevenLabs credits unless the presenter ticks
 * the box for that one request and then confirms the cost the Studio quotes.
 */
import { useId, useRef, useState, type FormEvent } from "react";
import useSWR from "swr";
import { TrackPicker } from "@/components/speed/TrackPicker";
import { Skeleton, Spinner } from "@/components/ui/States";
import type { Track } from "@/lib/api/types";
import { formatInt } from "@/lib/format";
import { MAQAM_IDS, MAX_PREVIEW_SECONDS, type MaqamId, type Persona, type PersonaId, type SourceKind, type StudioEstimate, type StudioPerformanceRequest, type StudioTrack } from "@/lib/stage/contract";
import type { StagePerformance } from "@/lib/stage/manifest";
import {
  MIN_FORM_SECONDS,
  STUDIO_STAGES,
  buildRequest,
  creditMeter,
  estimateFor,
  explainStudioError,
  followJob,
  performanceOfJob,
  stageLabel,
  costQuestion,
  excerptLabel,
  excerptWindow,
  sameExcerptFor,
  sentence,
  withLocalVoice,
  type StudioClient,
  type StudioProblem,
} from "@/lib/stage/studio";
import { maqamName } from "@/lib/stage/variants";
import { ExcerptChooser, TrackBrowser } from "./TrackBrowser";

type Phase =
  | { name: "idle" }
  | { name: "busy"; label: string; stage: string | null }
  | { name: "confirm"; request: StudioPerformanceRequest; estimate: StudioEstimate }
  | { name: "failed"; problem: StudioProblem; request: StudioPerformanceRequest | null };

const SOURCES: { kind: SourceKind; label: string }[] = [
  { kind: "library", label: "Library song" },
  { kind: "recording", label: "Our recording" },
  { kind: "sample", label: "Test tone" },
];

/** Where the excerpt starts and how long it is until the presenter moves the sliders. */
const DEFAULT_EXCERPT = { startS: 8, lengthS: MAX_PREVIEW_SECONDS };

export function StudioPanel({
  client,
  persona,
  cast,
  onPickPersona,
  onMade,
  carry = null,
}: {
  client: StudioClient;
  /** Who sings: the persona on stage. */
  persona: Persona;
  /** Everyone who can be chosen to sing. */
  cast: readonly Persona[];
  onPickPersona: (id: PersonaId) => void;
  onMade: (performance: StagePerformance) => void;
  /** A performance another persona has and this one has not: offered as "Generate this for …". */
  carry?: StagePerformance | null;
}) {
  const ids = useId();
  const health = useSWR(["studio:health", client.base], () => client.health(), { shouldRetryOnError: false });
  const credits = useSWR(health.data ? ["studio:credits", client.base] : null, () => client.credits(), { shouldRetryOnError: false });
  const maqamat = useSWR(health.data ? ["studio:maqamat", client.base] : null, () => client.maqamat(), { shouldRetryOnError: false, revalidateOnFocus: false });
  const personas = useSWR(health.data ? ["studio:personas", client.base] : null, () => client.personas(), { shouldRetryOnError: false, revalidateOnFocus: false });
  // Contract 1.2. `null` is an older Studio without the list: the public library's search is used instead.
  const tracks = useSWR(health.data ? ["studio:tracks", client.base] : null, () => client.tracks(), { shouldRetryOnError: false, revalidateOnFocus: false });

  const [kind, setKind] = useState<SourceKind>("library");
  const [track, setTrack] = useState<Track | null>(null);
  const [song, setSong] = useState<StudioTrack | null>(null);
  const [excerpt, setExcerpt] = useState(DEFAULT_EXCERPT);
  const [file, setFile] = useState<File | null>(null);
  const [license, setLicense] = useState("");
  const [startS, setStartS] = useState(String(DEFAULT_EXCERPT.startS));
  const [durationS, setDurationS] = useState(String(DEFAULT_EXCERPT.lengthS));
  const [maqamId, setMaqamId] = useState<MaqamId | null>(null);
  const [tonicHz, setTonicHz] = useState("");
  const [spend, setSpend] = useState(false);
  const [phase, setPhase] = useState<Phase>({ name: "idle" });
  const [last, setLast] = useState<{ seconds: number; origin: string } | null>(null);
  const running = useRef(false);

  const voice = personas.data?.find((entry) => entry.persona.id === persona.id)?.voices.elevenlabs;
  const liveReady = health.data?.live === true && voice?.ready === true;
  const liveReason = health.data?.live !== true ? (health.data?.providers.elevenlabs?.reason ?? "Live conversion is off.") : (voice?.reason ?? null);
  const chosenMaqam = maqamId ? maqamat.data?.find((m) => m.id === maqamId) : undefined;
  const busy = phase.name === "busy";
  /** The Studio's own list of songs that may be changed, when it has one. */
  const listed = tracks.data ?? null;
  const browsing = kind === "library" && listed !== null;
  /** Not known yet whether there is a list: show neither picker, or the page jumps when the answer comes. */
  const awaitingList = kind === "library" && tracks.data === undefined && !tracks.error;
  const chosen = song ? excerptWindow(song.duration_s, excerpt.startS, excerpt.lengthS) : null;
  const carryRequest = carry ? sameExcerptFor(carry, persona.id) : null;

  /** Another song opens at the part of its clip with the most singing, where the Studio knows it. */
  const pickSong = (next: StudioTrack) => {
    if (next.id !== song?.id && next.singing) setExcerpt((before) => ({ ...before, startS: next.singing?.start_s ?? before.startS }));
    setSong(next);
  };

  /** Send one request and follow it to the end. */
  const run = async (request: StudioPerformanceRequest) => {
    if (running.current) return;
    running.current = true;
    const started = performance.now();
    setLast(null);
    setPhase({ name: "busy", label: "Sending to the Studio", stage: null });
    try {
      const first = await client.create(request);
      const done = await followJob(client, first, { onUpdate: (job) => setPhase({ name: "busy", label: stageLabel(job.stage), stage: job.stage }) });
      const made = performanceOfJob(client, done);
      setLast({ seconds: (performance.now() - started) / 1000, origin: made.origin });
      setPhase({ name: "idle" });
      setSpend(false); // one tick pays for one request
      onMade(made);
    } catch (error) {
      setPhase({ name: "failed", problem: explainStudioError(error), request });
    } finally {
      running.current = false;
      void credits.mutate();
    }
  };

  /** A request that may spend is first priced and shown; one that cannot is sent straight away. */
  const launch = async (request: StudioPerformanceRequest) => {
    if (request.allow_live) {
      // Spending needs a second, informed yes: show what the Studio says it would cost first.
      setPhase({ name: "busy", label: "Asking what it would cost", stage: null });
      setPhase({ name: "confirm", request, estimate: await client.estimate(estimateFor(request)) });
      return;
    }
    await run(request);
  };

  /** The song, excerpt and maqam another persona already has, for the persona on stage. */
  const generateForPersona = async () => {
    if (busy || !carryRequest) return;
    try {
      await launch(spend && liveReady ? { ...carryRequest, allow_live: true } : carryRequest);
    } catch (error) {
      setPhase({ name: "failed", problem: explainStudioError(error), request: null });
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    let uploadId: string | null = null;
    try {
      if (kind === "recording") {
        if (!file || license.trim() === "") {
          setPhase({ name: "failed", problem: { title: "The recording is not ready", text: "Choose a recording and say what allows it to be changed, for example “Our own recording”.", localVoiceHelps: false }, request: null });
          return;
        }
        setPhase({ name: "busy", label: "Handing the recording to the Studio", stage: null });
        uploadId = (await client.upload(file, license.trim(), file.name)).upload_id;
      }
      const built = buildRequest({
        personaId: persona.id,
        kind,
        trackId: browsing ? (song?.id ?? null) : (track?.id ?? null),
        uploadId,
        // With the Studio's own list the excerpt comes from the sliders, already fitted into the clip.
        startS: browsing && chosen ? String(chosen.start) : startS,
        durationS: browsing && chosen ? String(chosen.length) : durationS,
        maqamId,
        tonicHz,
        voice: "auto",
        spend: spend && liveReady,
      });
      if ("problem" in built) {
        setPhase({ name: "failed", problem: { title: "The request is not complete", text: built.problem, localVoiceHelps: false }, request: null });
        return;
      }
      await launch(built.request);
    } catch (error) {
      setPhase({ name: "failed", problem: explainStudioError(error), request: null });
    }
  };

  if (health.error) {
    const problem = explainStudioError(health.error);
    return (
      <section aria-label="Studio" className="card p-5 md:p-6" data-testid="studio-panel" data-studio="down">
        <p className="eyebrow mb-2 text-ink-soft">Studio · this laptop only</p>
        <h3 className="text-lg font-medium">{problem.title}</h3>
        <p className="mt-1 text-sm text-ink-soft">{problem.text}</p>
        <button type="button" className="btn btn-ghost btn-sm mt-3" onClick={() => void health.mutate()}>
          Look again
        </button>
      </section>
    );
  }

  return (
    <section aria-label="Studio" className="card p-5 md:p-6" data-testid="studio-panel" data-studio={health.data ? "up" : "connecting"}>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <p className="eyebrow text-ink-soft">Studio · this laptop only</p>
        <p className="num text-xs text-ink-soft" role="status">
          {health.data ? `connected · v${health.data.version}` : "connecting…"}
        </p>
      </div>

      {credits.data && <CreditMeter credits={credits.data} />}

      <form onSubmit={(event) => void submit(event)} className="mt-4 flex flex-col gap-4" aria-busy={busy}>
        {carry && carryRequest && phase.name !== "confirm" && (
          <div className="flex flex-col gap-2 rounded-xl border border-ink bg-lime p-3 text-sm" data-testid="carry-note">
            <p>
              {persona.name} has not sung <span className="font-medium">{carry.source.title}</span>
              {carry.source.kind === "library" ? ` (${excerptLabel({ start: carry.source.start_s, end: carry.source.start_s + carry.source.duration_s })})` : ""} in{" "}
              {carry.maqam_id ? `maqam ${maqamName(carry.maqam_id)}` : "the original maqam"} yet. {cast.find((member) => member.id === carry.persona_id)?.name ?? carry.persona_id} has.
            </p>
            <button type="button" className="btn btn-dark btn-sm self-start" disabled={busy || !health.data} onClick={() => void generateForPersona()} data-testid="generate-for-persona">
              Generate this for {persona.name}
            </button>
          </div>
        )}
        <fieldset disabled={busy} className="flex min-w-0 flex-col gap-4">
          <legend className="mb-2 font-medium">Generate a performance</legend>

          <p className="eyebrow text-ink-soft">1 · The song</p>
          <div role="radiogroup" aria-label="Where the song comes from" className="flex flex-wrap gap-2">
            {SOURCES.map((source) => (
              <label
                key={source.kind}
                className={`cursor-pointer rounded-xl border border-ink px-3 py-1.5 text-sm transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 ${
                  kind === source.kind ? "bg-ink text-paper" : "bg-paper hover:bg-mist"
                }`}
              >
                <input type="radio" name={`${ids}-source`} className="sr-only" checked={kind === source.kind} onChange={() => setKind(source.kind)} />
                {source.label}
              </label>
            ))}
          </div>

          {awaitingList && (
            // As tall as the search field, the count and the list that replace it.
            <div className="grid gap-2" role="status" aria-label="Loading the songs">
              <Skeleton className="h-[50px]" />
              <Skeleton className="h-[40px]" />
              <Skeleton className="h-64" />
            </div>
          )}
          {browsing && listed && <TrackBrowser list={listed} selectedId={song?.id ?? null} onSelect={pickSong} />}
          {kind === "library" && !awaitingList && !browsing && (
            <div className="min-w-0">
              <TrackPicker selectedId={track?.id ?? null} onSelect={setTrack} />
              {track && (
                <p className="mt-2 text-sm text-ink-soft">
                  {track.title} is under {track.license.name}. The Studio works from the song&rsquo;s preview clip and refuses songs whose licence forbids changed versions.
                </p>
              )}
            </div>
          )}
          {kind === "recording" && (
            <div className="grid gap-3">
              <label className="grid gap-1 text-sm">
                <span className="font-medium">Recording (it stays on this laptop)</span>
                <input type="file" accept="audio/*" className="field text-sm" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
              </label>
              <label className="grid gap-1 text-sm">
                <span className="font-medium">What allows it to be changed</span>
                <input type="text" className="field" value={license} onChange={(event) => setLicense(event.target.value)} placeholder="Our own recording" autoComplete="off" />
              </label>
            </div>
          )}
          {kind === "sample" && <p className="text-sm text-ink-soft">A synthesised scale built into the Studio. It is for checking that everything runs, not for listening.</p>}

          <p className="eyebrow text-ink-soft">2 · The excerpt</p>
          {browsing || awaitingList ? (
            song && chosen ? (
              <ExcerptChooser
                key={song.id}
                base={client.base}
                track={song}
                window={chosen}
                onStart={(seconds) => setExcerpt((before) => ({ ...before, startS: seconds }))}
                onLength={(seconds) => setExcerpt((before) => ({ ...before, lengthS: seconds }))}
              />
            ) : (
              <p className="text-sm text-ink-soft">Pick a song above to hear it and choose up to {MAX_PREVIEW_SECONDS} seconds of it.</p>
            )
          ) : (
            <div className="grid grid-cols-2 gap-3">
              {kind !== "sample" && (
                <label className="grid gap-1 text-sm">
                  <span className="font-medium">{kind === "library" ? "Start in the preview (s)" : "Start (seconds)"}</span>
                  <input type="text" inputMode="decimal" className="field num" value={startS} onChange={(event) => setStartS(event.target.value)} />
                </label>
              )}
              <label className="grid gap-1 text-sm">
                <span className="font-medium">
                  Length ({MIN_FORM_SECONDS}–{MAX_PREVIEW_SECONDS} s)
                </span>
                <input type="text" inputMode="decimal" className="field num" value={durationS} onChange={(event) => setDurationS(event.target.value)} />
              </label>
            </div>
          )}

          <p className="eyebrow text-ink-soft">3 · Who sings</p>
          <div role="group" aria-label="Who sings" className="flex flex-wrap gap-2" data-testid="singer-picker">
            {cast.map((member) => (
              <button
                key={member.id}
                type="button"
                aria-pressed={member.id === persona.id}
                data-persona={member.id}
                onClick={() => onPickPersona(member.id)}
                className={`rounded-xl border border-ink px-3 py-1.5 text-sm transition-colors ${member.id === persona.id ? "bg-ink text-paper" : "bg-paper hover:bg-mist"}`}
              >
                {member.name}
              </button>
            ))}
          </div>

          <p className="eyebrow text-ink-soft">4 · The maqam</p>
          <div className="grid grid-cols-2 gap-3">
            <label className="grid gap-1 text-sm">
              <span className="font-medium">Maqam</span>
              <select className="field" value={maqamId ?? ""} onChange={(event) => setMaqamId(event.target.value === "" ? null : (event.target.value as MaqamId))} data-testid="maqam-select">
                <option value="">Original (as sung)</option>
                {MAQAM_IDS.map((id) => (
                  <option key={id} value={id}>
                    {maqamat.data?.find((m) => m.id === id)?.name ?? maqamName(id)}
                  </option>
                ))}
              </select>
            </label>
            {maqamId && (
              <label className="grid gap-1 text-sm">
                <span className="font-medium">Tonic (Hz), optional</span>
                <input type="text" inputMode="decimal" className="field num" value={tonicHz} onChange={(event) => setTonicHz(event.target.value)} placeholder="detected" aria-describedby={`${ids}-tonic`} />
              </label>
            )}
          </div>
          {maqamId && (
            <p id={`${ids}-tonic`} className="text-sm text-ink-soft">
              Leave the tonic empty and the Studio finds it. If it says the tonic is uncertain, type the right one and generate it again.
              {chosenMaqam?.backing === "reduced" ? ` ${chosenMaqam.name} has quarter tones the recorded harmony does not play, so the Studio mutes the harmony and adds a drone on the tonic.` : ""}
            </p>
          )}

          <p className="eyebrow text-ink-soft">5 · The voice</p>
          <label className={`flex items-start gap-3 rounded-xl border border-ink p-3 text-sm ${liveReady ? "bg-paper" : "bg-mist text-ink-soft"}`}>
            <input type="checkbox" className="mt-1 size-4" checked={spend && liveReady} disabled={!liveReady} onChange={(event) => setSpend(event.target.checked)} aria-describedby={`${ids}-live`} />
            <span>
              <span className="block font-medium">Convert the voice with ElevenLabs for this one (spends credits)</span>
              <span id={`${ids}-live`} className="block">
                {liveReady
                  ? "You will see the cost and confirm it before anything is sent."
                  : `Not available: ${sentence(liveReason ?? "the Studio has not answered yet")} Without it the Studio uses a conversion it already has, or the local voice.`}
              </span>
            </span>
          </label>
        </fieldset>

        {phase.name === "confirm" ? (
          <div role="alertdialog" aria-label="Confirm the cost" className="flex flex-col gap-3 rounded-xl border border-ink bg-lime p-3 text-sm" data-testid="studio-confirm">
            <p>{costQuestion(phase.estimate, formatInt).text}</p>
            <div className="flex flex-wrap gap-2">
              {costQuestion(phase.estimate, formatInt).proceed && (
                <button type="button" className="btn btn-dark btn-sm" onClick={() => void run(phase.request)}>
                  {costQuestion(phase.estimate, formatInt).proceed}
                </button>
              )}
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => void run(withLocalVoice(phase.request))}>
                Use the local voice instead
              </button>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setPhase({ name: "idle" })}>
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <button type="submit" className="btn btn-primary self-start" disabled={busy || !health.data} data-testid="studio-make">
            {busy && <Spinner size={18} />}
            {busy ? "Working…" : "Generate"}
          </button>
        )}

        {phase.name === "busy" && (
          <div role="status" data-testid="studio-progress" className="flex flex-col gap-2 text-sm">
            <p className="font-medium">{phase.label}…</p>
            {/* The steps as the Studio reports them: done, the one it is on, and what is still to come. */}
            <ol aria-hidden className="grid gap-1 sm:grid-cols-2">
              {STUDIO_STAGES.map((stage, index) => {
                const at = STUDIO_STAGES.findIndex((s) => s.id === phase.stage);
                const state = at < 0 || index > at ? "to come" : index < at ? "done" : "now";
                return (
                  <li key={stage.id} data-state={state} className={`flex items-center gap-2 ${state === "now" ? "font-medium" : state === "done" ? "" : "text-ink-soft"}`}>
                    <span className={`size-2.5 flex-none rounded-full border border-ink ${state === "done" ? "bg-ink" : state === "now" ? "animate-pulse bg-lime" : "bg-paper"}`} />
                    {stage.label}
                  </li>
                );
              })}
            </ol>
          </div>
        )}
        {phase.name === "failed" && (
          <div role="alert" data-testid="studio-problem" className="flex flex-col gap-2 rounded-xl border border-ink bg-mist p-3 text-sm">
            <p className="font-medium">{phase.problem.title}</p>
            <p className="break-words">{phase.problem.text}</p>
            {phase.problem.localVoiceHelps && phase.request && (
              <button type="button" className="btn btn-ghost btn-sm self-start" onClick={() => void run(withLocalVoice(phase.request!))}>
                Use the local voice
              </button>
            )}
          </div>
        )}
        {phase.name === "idle" && last && (
          <div className="grid justify-items-start gap-2">
            <p role="status" data-testid="studio-done" className="text-sm text-ink-soft">
              Made in <span className="num text-ink">{last.seconds.toFixed(1)} s</span> on this laptop. It is on stage above
              {last.origin === "local" ? ", made with the local voice" : last.origin === "cached" ? ", from the cache" : last.origin === "live" ? ", converted just now" : ""}.
            </p>
            {/* The player and the switch to the original are at the top of this column, a long scroll away. */}
            <a href="#on-stage" className="btn btn-ghost btn-sm" data-testid="to-player">
              Go to the player
            </a>
          </div>
        )}
      </form>

      {health.data && (
        <details className="mt-4 text-sm text-ink-soft">
          <summary className="cursor-pointer font-medium text-ink">What each step is using</summary>
          <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
            {Object.entries(health.data.stages).map(([stage, implementation]) => (
              <div key={stage} className="contents">
                <dt className="num text-ink">{stage}</dt>
                <dd className="min-w-0 break-words">{implementation}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
    </section>
  );
}

/** The credits as the Studio reports them. Every number here is the Studio's; nothing is worked out on the page but the bar's width. */
export function CreditMeter({ credits }: { credits: Parameters<typeof creditMeter>[0] }) {
  const meter = creditMeter(credits);
  return (
    <div data-testid="credit-meter" className="rounded-xl border border-ink bg-paper p-3 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <p className="font-medium">ElevenLabs credits</p>
        <p className="num text-xs">
          <span className={`mr-1.5 inline-block size-2 rounded-full border border-ink ${meter.live ? "bg-lime" : "bg-paper"}`} aria-hidden />
          live conversion {meter.live ? "on" : "off"}
        </p>
      </div>
      <div
        role="meter"
        aria-label="Credits spent this month against the Studio's cap"
        aria-valuemin={0}
        aria-valuemax={meter.cap}
        aria-valuenow={Math.min(meter.spent, meter.cap)}
        aria-valuetext={`${formatInt(meter.spent)} of ${formatInt(meter.cap)} credits spent`}
        className="mt-2 h-3 overflow-hidden rounded-full border border-ink bg-mist"
      >
        <div className="h-full bg-ink" style={{ width: `${meter.spentShare * 100}%` }} />
      </div>
      <p className="mt-2">
        <span className="num">{formatInt(meter.spent)}</span> of <span className="num">{formatInt(meter.cap)}</span> spent this month (the Studio&rsquo;s own cap).
        {meter.accountRemaining !== null && (
          <>
            {" "}
            The account has <span className="num">{formatInt(meter.accountRemaining)}</span>
            {meter.accountLimit !== null ? (
              <>
                {" "}
                of <span className="num">{formatInt(meter.accountLimit)}</span>
              </>
            ) : null}{" "}
            left.
          </>
        )}
      </p>
      <p className="mt-1 text-ink-soft">
        <span className="num">{formatInt(meter.reserve)}</span> are kept back for the live demonstration: {meter.reserveOpen ? "open, because the Studio was started in presentation mode" : "closed until the Studio is started in presentation mode"}.
      </p>
      <p className="mt-1 text-xs text-ink-soft">{meter.source}.</p>
    </div>
  );
}
