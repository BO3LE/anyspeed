/**
 * Talking to the Studio service (docs/STUDIO_CONTRACT.md, section 5).
 *
 * The Studio runs on the presenter's laptop only. The public site is built without a Studio address,
 * and then nothing in this file is ever called: the Stage plays the performances shipped with the site.
 */
import {
  MAX_PREVIEW_SECONDS,
  isPersonaId,
  type MaqamId,
  type SourceKind,
} from "./contract";
import type {
  MaqamSpec,
  Performance,
  Persona,
  ProviderName,
  StudioCredits,
  StudioError,
  StudioEstimate,
  StudioEstimateRequest,
  StudioHealth,
  StudioJob,
  StudioPerformanceRequest,
  StudioTrack,
  StudioTrackList,
  TonicNote,
  TrackSinging,
} from "./contract";
import { parsePerformance, type StagePerformance } from "./manifest";

const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "[::1]"]);

/**
 * The Studio's address, or null. Only an address on this computer is accepted: the Studio is never
 * deployed, so anything else is a mistake in the configuration and is ignored.
 */
export function studioAddress(raw: string | null | undefined): string | null {
  const text = raw?.trim();
  if (!text) return null;
  try {
    const url = new URL(text);
    return url.protocol === "http:" && LOOPBACK_HOSTS.has(url.hostname) ? url.origin : null;
  } catch {
    return null;
  }
}

/** Set NEXT_PUBLIC_STUDIO_URL=http://127.0.0.1:8100 for the build on the presenter's laptop. Unset: no Studio panel. */
export const STUDIO_URL: string | null = studioAddress(process.env.NEXT_PUBLIC_STUDIO_URL);

/** The Studio answered with an error of its own (`{"error": {"code", "message"}}`). */
export class StudioRequestError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "StudioRequestError";
  }
}

/** Nothing answered at the Studio's address: it is not running, or the browser was not allowed to reach it. */
export class StudioUnreachableError extends Error {
  constructor(readonly base: string) {
    super(`Nothing answered at ${base}.`);
    this.name = "StudioUnreachableError";
  }
}

export type Fetcher = (input: string, init?: RequestInit) => Promise<Response>;

async function call<T>(fetcher: Fetcher, base: string, path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetcher(`${base}${path}`, init);
  } catch {
    throw new StudioUnreachableError(base);
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const error = (body as Partial<StudioError> | null)?.error;
    throw new StudioRequestError(
      typeof error?.code === "string" ? error.code : "internal_error",
      typeof error?.message === "string" && error.message !== "" ? error.message : `The Studio answered with status ${response.status}.`,
      response.status,
    );
  }
  return body as T;
}

const json = (body: unknown): RequestInit => ({ method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

export interface StudioPersonaEntry {
  persona: Persona;
  voices: Record<ProviderName, { ready: boolean; reason: string | null }>;
  avatar: unknown;
}

export interface StudioClient {
  base: string;
  health(): Promise<StudioHealth>;
  credits(): Promise<StudioCredits>;
  maqamat(): Promise<MaqamSpec[]>;
  personas(): Promise<StudioPersonaEntry[]>;
  estimate(body: StudioEstimateRequest): Promise<StudioEstimate>;
  /** Hand over a recording. It stays on the laptop. `license` says what allows it to be changed. */
  upload(file: Blob, license: string, filename?: string): Promise<{ upload_id: string; duration_s: number }>;
  create(body: StudioPerformanceRequest): Promise<StudioJob>;
  job(id: string): Promise<StudioJob>;
  /** Where a finished performance's manifest lives; its audio and tracks are next to it. */
  manifestUrl(id: string): string;
  /**
   * The library songs the Studio may change (contract 1.2). Null when the Studio is older and has no such
   * list: the page then searches the public library instead and does without the original's preview.
   */
  tracks(): Promise<StudioTrackList | null>;
}

function isText(value: unknown): value is string {
  return typeof value === "string" && value !== "";
}

/** The answer of `GET /v1/tracks` with anything malformed left out, or null when it is not a track list at all. */
export function parseTrackList(value: unknown): StudioTrackList | null {
  const list = (value as { tracks?: unknown } | null)?.tracks;
  if (!Array.isArray(list)) return null;
  const tracks: StudioTrack[] = [];
  for (const entry of list as Partial<StudioTrack>[]) {
    if (!entry || !isText(entry.id) || !isText(entry.title) || !isText(entry.audio_url) || !isText(entry.license)) continue;
    tracks.push({
      id: entry.id,
      title: entry.title,
      artist: isText(entry.artist) ? entry.artist : null,
      genre: isText(entry.genre) ? entry.genre : null,
      license: entry.license,
      license_url: isText(entry.license_url) ? entry.license_url : null,
      duration_s: typeof entry.duration_s === "number" && Number.isFinite(entry.duration_s) && entry.duration_s > 0 ? entry.duration_s : 0,
      audio_url: entry.audio_url,
      singing: parseSinging(entry.singing),
    });
  }
  const count = (n: unknown, least: number) => (typeof n === "number" && Number.isFinite(n) && n >= least ? Math.round(n) : least);
  const { eligible, total } = value as { eligible?: unknown; total?: unknown };
  const allowed = count(eligible, tracks.length);
  return { tracks, eligible: allowed, total: count(total, allowed) };
}

/** Below either of these a song counts as having little singing (see `littleSinging`). */
const LEAST_SUNG = 0.4;
const LEAST_SHARE = 0.05;

const isShare = (n: unknown): n is number => typeof n === "number" && n >= 0 && n <= 1;

function parseSinging(value: unknown): TrackSinging | null {
  const found = value as Partial<TrackSinging> | null | undefined;
  if (!found || typeof found.start_s !== "number" || !Number.isFinite(found.start_s) || found.start_s < 0) return null;
  return isShare(found.sung) && isShare(found.share) ? { start_s: found.start_s, sung: found.sung, share: found.share } : null;
}

/**
 * Whether the Studio measured so little singing in a song that a persona has next to nothing to sing.
 * A song that was not measured is not called an instrumental.
 */
export const littleSinging = (track: Pick<StudioTrack, "singing">): boolean =>
  track.singing !== null && (track.singing.sung < LEAST_SUNG || track.singing.share < LEAST_SHARE);

/** The songs with singing first, each group in the order it came. */
export function singingFirst<T extends Pick<StudioTrack, "singing">>(tracks: readonly T[]): T[] {
  return [...tracks.filter((track) => !littleSinging(track)), ...tracks.filter(littleSinging)];
}

/**
 * Where a library song's preview clip can be played from: the Studio's own address and nothing else,
 * so the page keeps working without a network. Null when the link points anywhere else.
 */
export function trackAudioUrl(base: string, track: Pick<StudioTrack, "audio_url">): string | null {
  try {
    const home = new URL(base);
    const url = new URL(track.audio_url, `${home.origin}/`);
    return url.origin === home.origin ? url.href : null;
  } catch {
    return null;
  }
}

/** Lower case and without accents, so "selma kürz" finds "Selma Kurz". */
const fold = (text: string): string => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/**
 * The songs whose title or artist holds every word of the query, in the order given. Upper and lower
 * case are the same; an empty query returns every song.
 */
export function searchTracks<T extends Pick<StudioTrack, "title" | "artist">>(tracks: readonly T[], query: string): T[] {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (words.length === 0) return [...tracks];
  return tracks.filter((track) => {
    const text = `${fold(track.title)} ${fold(track.artist ?? "")}`;
    return words.every((word) => text.includes(word));
  });
}

export function studioClient(base: string, fetcher: Fetcher = (input, init) => fetch(input, init)): StudioClient {
  return {
    base,
    health: () => call<StudioHealth>(fetcher, base, "/health"),
    credits: () => call<StudioCredits>(fetcher, base, "/v1/credits"),
    maqamat: async () => (await call<{ maqamat: MaqamSpec[] }>(fetcher, base, "/v1/maqamat")).maqamat,
    personas: async () => (await call<{ personas: StudioPersonaEntry[] }>(fetcher, base, "/v1/personas")).personas,
    estimate: (body) => call<StudioEstimate>(fetcher, base, "/v1/estimate", json(body)),
    upload: (file, license, filename) => {
      const form = new FormData();
      form.append("file", file, filename ?? "recording");
      form.append("license", license);
      return call<{ upload_id: string; duration_s: number }>(fetcher, base, "/v1/uploads", { method: "POST", body: form });
    },
    create: (body) => call<StudioJob>(fetcher, base, "/v1/performances", json(body)),
    job: (id) => call<StudioJob>(fetcher, base, `/v1/performances/${encodeURIComponent(id)}`),
    manifestUrl: (id) => `${base}/v1/performances/${encodeURIComponent(id)}/files/performance.json`,
    tracks: async () => {
      try {
        return parseTrackList(await call<unknown>(fetcher, base, "/v1/tracks"));
      } catch (error) {
        // A Studio from before contract 1.2 answers "no such address".
        if (error instanceof StudioRequestError && (error.status === 404 || error.status === 405)) return null;
        throw error;
      }
    },
  };
}

/** The pipeline's stages in the order they run, with the words shown while one is running. */
export const STUDIO_STAGES = [
  { id: "separate", label: "Separating the voice" },
  { id: "voice", label: "Changing the voice" },
  { id: "pitch", label: "Reading the melody" },
  { id: "maqam", label: "Applying the maqam" },
  { id: "mix", label: "Mixing" },
  { id: "visemes", label: "Shaping the mouth" },
] as const;

export function stageLabel(stage: string | null): string {
  return STUDIO_STAGES.find((s) => s.id === stage)?.label ?? "Working";
}

export interface FollowOptions {
  onUpdate?: (job: StudioJob) => void;
  intervalMs?: number;
  timeoutMs?: number;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
  signal?: AbortSignal;
}

/** Ask about a job until it is done or has failed. A job that takes longer than the timeout is reported as such. */
export async function followJob(client: Pick<StudioClient, "job">, first: StudioJob, options: FollowOptions = {}): Promise<StudioJob> {
  const { onUpdate, intervalMs = 350, timeoutMs = 240_000, signal } = options;
  const sleep = options.sleep ?? ((ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms)));
  const now = options.now ?? (() => Date.now());
  const started = now();
  let job = first;
  onUpdate?.(job);
  while (job.status === "queued" || job.status === "running") {
    if (signal?.aborted) throw new DOMException("The wait was cancelled.", "AbortError");
    if (now() - started > timeoutMs) throw new StudioRequestError("internal_error", "The Studio is taking too long. The job may still finish; look at the Studio's own log.", 504);
    await sleep(intervalMs);
    job = await client.job(job.id);
    onUpdate?.(job);
  }
  return job;
}

/** A finished job as something the Stage can play. Throws when the job failed or its manifest is not acceptable. */
export function performanceOfJob(client: Pick<StudioClient, "manifestUrl">, job: StudioJob): StagePerformance {
  if (job.status === "failed" || job.error) {
    throw new StudioRequestError(job.error?.code ?? "internal_error", job.error?.message ?? "The performance could not be made.", 500);
  }
  if (job.status !== "done" || !job.performance) throw new StudioRequestError("internal_error", "The Studio finished without a performance.", 500);
  return parsePerformance(job.performance, client.manifestUrl(job.id));
}

export interface StudioProblem {
  title: string;
  text: string;
  /** True when the same request would work with the local voice, which never spends anything. */
  localVoiceHelps: boolean;
}

/** An error from the Studio in the presenter's words (docs/STUDIO.md, "For Phase 6"). */
export function explainStudioError(error: unknown): StudioProblem {
  if (error instanceof StudioUnreachableError) {
    return {
      title: "The Studio is not running",
      text: `Nothing answered at ${error.base}. Start the Studio on this laptop and try again. The performances below still play without it.`,
      localVoiceHelps: false,
    };
  }
  if (error instanceof StudioRequestError) {
    switch (error.code) {
      case "provider_unavailable":
        return { title: "The voice service is busy or out of reach", text: `${error.message} Try again in a moment, or use the local voice.`, localVoiceHelps: true };
      case "budget_exceeded":
        return { title: "The credits are the limit", text: `${error.message} The local voice costs nothing.`, localVoiceHelps: true };
      case "live_disabled":
        return { title: "Live conversion is switched off", text: `${error.message} The local voice still works.`, localVoiceHelps: true };
      case "copyrighted_material":
        return { title: "The voice service refused this audio", text: `${error.message} Use a recording the team owns, or the local voice.`, localVoiceHelps: true };
      case "license_forbids_changes":
        return { title: "This song may not be changed", text: error.message, localVoiceHelps: false };
      case "too_long":
        return { title: "The excerpt is too long", text: error.message, localVoiceHelps: false };
      case "upload_too_large":
        return { title: "The recording is too large", text: error.message, localVoiceHelps: false };
      case "unknown_persona":
      case "unknown_maqam":
      case "not_found":
      case "bad_request":
        return { title: "The Studio did not accept the request", text: error.message, localVoiceHelps: false };
      default:
        return { title: "The Studio ran into a problem", text: error.message, localVoiceHelps: false };
    }
  }
  return { title: "Something went wrong", text: error instanceof Error ? error.message : String(error), localVoiceHelps: false };
}

export interface CreditMeter {
  /** Where the numbers come from, in words. */
  source: string;
  /** Credits left on the account this month, when the account was read. */
  accountRemaining: number | null;
  accountLimit: number | null;
  /** The Studio's own monthly cap and what it has recorded as spent. */
  cap: number;
  spent: number;
  /** Share of the cap already spent, 0 to 1. */
  spentShare: number;
  /** Kept back for the live demonstration, and whether this run may use it. */
  reserve: number;
  reserveOpen: boolean;
  live: boolean;
}

const CREDIT_SOURCES: Record<StudioCredits["source"], string> = {
  account: "Read from the ElevenLabs account",
  ledger: "The Studio's own record (the account was not read)",
  mock: "Invented development numbers, not a real account",
};

/** The numbers of GET /v1/credits as the meter shows them. Nothing is derived that the Studio did not say. */
export function creditMeter(credits: StudioCredits): CreditMeter {
  const cap = Math.max(0, credits.ledger.month_cap);
  const spent = Math.max(0, credits.ledger.month_spent);
  return {
    source: CREDIT_SOURCES[credits.source] ?? "Unknown source",
    accountRemaining: credits.remaining,
    accountLimit: credits.limit,
    cap,
    spent,
    spentShare: cap > 0 ? Math.min(1, spent / cap) : 0,
    reserve: Math.max(0, credits.ledger.live_reserve),
    reserveOpen: credits.ledger.presentation === true,
    live: credits.live,
  };
}

/** What the presenter typed into the Studio panel, as typed. */
export interface StudioForm {
  personaId: string;
  kind: SourceKind;
  /** The library song, for kind "library". */
  trackId: string | null;
  /** The recording handed over, for kind "recording". */
  uploadId: string | null;
  startS: string;
  durationS: string;
  maqamId: MaqamId | null;
  /** Empty: the Studio finds the tonic itself. */
  tonicHz: string;
  /** Contract 1.3: the tonic chosen by name. When set it is sent in place of `tonicHz`. */
  tonicNote?: TonicNote | "";
  /** `local` asks for the local voice outright; `auto` lets the Studio choose (a cached conversion, else the local voice). */
  voice: "auto" | "local";
  /** The presenter ticked "spend credits" for this one request. Nothing else ever sets allow_live. */
  spend: boolean;
}

export const MIN_FORM_SECONDS = 3;
export const TONIC_RANGE_HZ = [20, 2000] as const;

const number = (text: string): number | null => {
  const trimmed = text.trim().replace(",", ".");
  if (trimmed === "") return null;
  const value = Number(trimmed);
  return Number.isFinite(value) ? value : NaN;
};

/**
 * The request for the Studio, or what is wrong with the form in the presenter's words.
 * `allow_live` is in the request only when the presenter asked for it; a request without it cannot spend.
 */
export function buildRequest(form: StudioForm): { request: StudioPerformanceRequest } | { problem: string } {
  if (!isPersonaId(form.personaId)) return { problem: "Choose a persona first." };
  const duration = number(form.durationS);
  if (duration === null || Number.isNaN(duration) || duration < MIN_FORM_SECONDS || duration > MAX_PREVIEW_SECONDS) {
    return { problem: `The length is between ${MIN_FORM_SECONDS} and ${MAX_PREVIEW_SECONDS} seconds.` };
  }
  let source: StudioPerformanceRequest["source"];
  let start = 0;
  if (form.kind === "sample") {
    source = { kind: "sample" };
  } else {
    const typed = number(form.startS);
    if (Number.isNaN(typed) || (typed !== null && typed < 0)) return { problem: "The start is a number of seconds, 0 or more." };
    start = typed ?? 0;
    if (form.kind === "library") {
      if (!form.trackId) return { problem: "Pick a song from the library." };
      source = { kind: "library", track_id: form.trackId };
    } else {
      if (!form.uploadId) return { problem: "Choose a recording and say what allows it to be changed." };
      source = { kind: "recording", upload_id: form.uploadId };
    }
  }
  const request: StudioPerformanceRequest = { persona_id: form.personaId, maqam_id: form.maqamId, source, start_s: start, duration_s: duration };
  if (form.maqamId !== null && form.tonicNote) {
    request.tonic_note = form.tonicNote;
  } else if (form.maqamId !== null) {
    const tonic = number(form.tonicHz);
    if (Number.isNaN(tonic) || (tonic !== null && (tonic < TONIC_RANGE_HZ[0] || tonic > TONIC_RANGE_HZ[1]))) {
      return { problem: `The tonic is a frequency between ${TONIC_RANGE_HZ[0]} and ${TONIC_RANGE_HZ[1]} Hz, or empty to let the Studio find it.` };
    }
    if (tonic !== null) request.tonic_hz = tonic;
  }
  if (form.voice === "local") request.provider = "local-dsp";
  else if (form.spend) request.allow_live = true;
  return { request };
}

/** The part of a preview clip that would be sent: where it starts, how long it is, and how far the start may go. */
export interface ExcerptWindow {
  start: number;
  length: number;
  end: number;
  /** The latest start that still leaves room for the whole length. */
  maxStart: number;
}

export const EXCERPT_STEP_S = 0.5;

/**
 * Fit a start and a length into a clip: the length between MIN_FORM_SECONDS and MAX_PREVIEW_SECONDS (and
 * never longer than the clip), the start so that the excerpt ends inside the clip.
 */
export function excerptWindow(clipS: number, startS: number, lengthS: number): ExcerptWindow {
  const clip = Number.isFinite(clipS) && clipS > 0 ? clipS : MAX_PREVIEW_SECONDS;
  const longest = Math.max(MIN_FORM_SECONDS, Math.min(MAX_PREVIEW_SECONDS, clip));
  const length = Math.min(longest, Math.max(MIN_FORM_SECONDS, Number.isFinite(lengthS) ? lengthS : longest));
  const maxStart = Math.max(0, Math.floor((clip - length) / EXCERPT_STEP_S + 1e-9) * EXCERPT_STEP_S);
  const start = Math.min(maxStart, Math.max(0, Number.isFinite(startS) ? startS : 0));
  return { start, length, end: start + length, maxStart };
}

const halfClock = (seconds: number): string => {
  const halves = Math.max(0, Math.round(seconds * 2));
  const whole = Math.floor(halves / 2);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}${halves % 2 === 1 ? ".5" : ""}`;
};

/** An excerpt as the presenter reads it: "0:08–0:23". Half seconds are shown, because the slider moves in them. */
export function excerptLabel(window: Pick<ExcerptWindow, "start" | "end">): string {
  return `${halfClock(window.start)}–${halfClock(window.end)}`;
}

/**
 * The request that makes the same song, excerpt and maqam for another persona, or null when that cannot
 * be asked for: a recording was handed over once and its manifest does not name the upload, and a mock
 * sample was never made by the Studio. The request cannot spend anything; the panel adds `allow_live`
 * only when the presenter ticked the box, as for any other request.
 */
export function sameExcerptFor(performance: Pick<Performance, "source" | "maqam_id" | "origin">, personaId: string): StudioPerformanceRequest | null {
  if (!isPersonaId(personaId) || performance.origin === "mock") return null;
  const { kind, track_id, start_s, duration_s } = performance.source;
  if (!Number.isFinite(duration_s) || duration_s <= 0) return null;
  const duration = Math.min(MAX_PREVIEW_SECONDS, duration_s);
  if (kind === "library" && track_id) {
    return { persona_id: personaId, maqam_id: performance.maqam_id, source: { kind: "library", track_id }, start_s: Number.isFinite(start_s) ? start_s : 0, duration_s: duration };
  }
  if (kind === "sample") return { persona_id: personaId, maqam_id: performance.maqam_id, source: { kind: "sample" }, start_s: 0, duration_s: duration };
  return null;
}

/** The same request with the local voice, which never spends anything. */
export function withLocalVoice(request: StudioPerformanceRequest): StudioPerformanceRequest {
  const { allow_live: _dropped, ...rest } = request;
  void _dropped;
  return { ...rest, provider: "local-dsp" };
}

/** The question an estimate answers for this request: what it would cost if the presenter agreed. */
export function estimateFor(request: StudioPerformanceRequest): StudioEstimateRequest {
  return {
    persona_id: request.persona_id,
    duration_s: request.duration_s ?? MAX_PREVIEW_SECONDS,
    provider: request.provider ?? "auto",
    source: request.source,
    start_s: request.start_s,
    allow_live: true,
  };
}

/** Ends a sentence that came without its full stop. */
export function sentence(text: string): string {
  const trimmed = text.trim();
  return /[.!?]$/.test(trimmed) ? trimmed : `${trimmed}.`;
}

export interface CostQuestion {
  /** What the presenter is told before anything is sent. */
  text: string;
  /** The words on the button that goes ahead, or null when the Studio would refuse. */
  proceed: string | null;
  /** True when going ahead spends credits. */
  spends: boolean;
}

/**
 * What an estimate means, in words. Whether credits would be spent is read from the number of credits, not
 * from the provider's name: a Studio pointed at a test server names its provider differently, and the
 * question "does this cost anything?" must have the same answer either way.
 */
export function costQuestion(estimate: StudioEstimate, format: (n: number) => string = String): CostQuestion {
  if (!estimate.allowed) {
    return { text: `The Studio would not allow this: ${sentence(estimate.reason ?? "no reason given")}`, proceed: null, spends: false };
  }
  if (estimate.cached) {
    return { text: "This voice conversion is already in the cache. It costs nothing.", proceed: "Make it", spends: false };
  }
  if (estimate.credits > 0) {
    const credits = format(estimate.credits);
    return { text: `The Studio estimates ${credits} credits for this conversion.`, proceed: `Spend about ${credits} credits`, spends: true };
  }
  const why = sentence(estimate.reason ?? "ElevenLabs would not be used: the Studio would choose another voice");
  return { text: `${why} Nothing would be spent.`, proceed: "Make it", spends: false };
}
