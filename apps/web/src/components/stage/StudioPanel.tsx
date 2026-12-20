"use client";

/**
 * The presenter's panel: ask the Studio on this laptop for a new performance.
 *
 * It is only on the page when the site was built with the Studio's address (NEXT_PUBLIC_STUDIO_URL),
 * which the public site never is. Nothing here can spend ElevenLabs credits unless the presenter ticks
 * the box for that one request and then confirms the cost the Studio quotes.
 */
import { useId, useRef, useState, type FormEvent } from "react";
import useSWR from "swr";
import { TrackPicker } from "@/components/speed/TrackPicker";
import { Spinner } from "@/components/ui/States";
import type { Track } from "@/lib/api/types";
import { formatInt } from "@/lib/format";
import { MAQAM_IDS, MAX_PREVIEW_SECONDS, type MaqamId, type Persona, type SourceKind, type StudioEstimate, type StudioPerformanceRequest } from "@/lib/stage/contract";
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
  sentence,
  withLocalVoice,
  type StudioClient,
  type StudioProblem,
} from "@/lib/stage/studio";
import { maqamName } from "@/lib/stage/variants";

type Phase =
  | { name: "idle" }
  | { name: "busy"; label: string; stage: string | null }
  | { name: "confirm"; request: StudioPerformanceRequest; estimate: StudioEstimate }
  | { name: "failed"; problem: StudioProblem; request: StudioPerformanceRequest | null };

/** The Studio's reasons come with or without a full stop; shown inside a paragraph they need one. */

const SOURCES: { kind: SourceKind; label: string }[] = [
  { kind: "library", label: "Library song" },
  { kind: "recording", label: "Our recording" },
  { kind: "sample", label: "Test tone" },
];

export function StudioPanel({ client, persona, onMade }: { client: StudioClient; persona: Persona; onMade: (performance: StagePerformance) => void }) {
  const ids = useId();
  const health = useSWR(["studio:health", client.base], () => client.health(), { shouldRetryOnError: false });
  const credits = useSWR(health.data ? ["studio:credits", client.base] : null, () => client.credits(), { shouldRetryOnError: false });
  const maqamat = useSWR(health.data ? ["studio:maqamat", client.base] : null, () => client.maqamat(), { shouldRetryOnError: false, revalidateOnFocus: false });
  const personas = useSWR(health.data ? ["studio:personas", client.base] : null, () => client.personas(), { shouldRetryOnError: false, revalidateOnFocus: false });

  const [kind, setKind] = useState<SourceKind>("library");
  const [track, setTrack] = useState<Track | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [license, setLicense] = useState("");
  const [startS, setStartS] = useState("10");
  const [durationS, setDurationS] = useState("12");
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
      const built = buildRequest({ personaId: persona.id, kind, trackId: track?.id ?? null, uploadId, startS, durationS, maqamId, tonicHz, voice: "auto", spend: spend && liveReady });
      if ("problem" in built) {
        setPhase({ name: "failed", problem: { title: "The request is not complete", text: built.problem, localVoiceHelps: false }, request: null });
        return;
      }
      if (built.request.allow_live) {
        // Spending needs a second, informed yes: show what the Studio says it would cost first.
        setPhase({ name: "busy", label: "Asking what it would cost", stage: null });
        setPhase({ name: "confirm", request: built.request, estimate: await client.estimate(estimateFor(built.request)) });
        return;
      }
      await run(built.request);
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
        <fieldset disabled={busy} className="flex min-w-0 flex-col gap-4">
          <legend className="mb-2 font-medium">Make {persona.name} sing something new</legend>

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

          {kind === "library" && (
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

          <div className="grid grid-cols-2 gap-3">
            <label className="grid gap-1 text-sm">
              <span className="font-medium">Maqam</span>
              <select className="field" value={maqamId ?? ""} onChange={(event) => setMaqamId(event.target.value === "" ? null : (event.target.value as MaqamId))}>
                <option value="">As sung</option>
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
              Leave the tonic empty and the Studio finds it. If it says the tonic is uncertain, type the right one and make it again.
              {chosenMaqam?.backing === "reduced" ? ` ${chosenMaqam.name} has quarter tones the recorded harmony does not play, so the Studio mutes the harmony and adds a drone on the tonic.` : ""}
            </p>
          )}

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
            {busy ? "Working…" : `Make the performance`}
          </button>
        )}

        {phase.name === "busy" && (
          <div role="status" data-testid="studio-progress" className="flex flex-col gap-2 text-sm">
            <p className="font-medium">{phase.label}…</p>
            <ol aria-hidden className="flex gap-1">
              {STUDIO_STAGES.map((stage, index) => {
                const at = STUDIO_STAGES.findIndex((s) => s.id === phase.stage);
                return <li key={stage.id} title={stage.label} className={`h-1.5 flex-1 rounded-full border border-ink ${at >= 0 && index <= at ? "bg-ink" : "bg-paper"}`} />;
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
          <p role="status" data-testid="studio-done" className="text-sm text-ink-soft">
            Made in <span className="num text-ink">{last.seconds.toFixed(1)} s</span> on this laptop. It is selected above
            {last.origin === "local" ? ", made with the local voice" : last.origin === "cached" ? ", from the cache" : last.origin === "live" ? ", converted just now" : ""}.
          </p>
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
