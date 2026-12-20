/**
 * Loading performances: the index, each performance.json, and the tracks it points to.
 *
 * Everything read from a file is checked before the Stage uses it, so a damaged or half-written
 * manifest shows up as one clear message and never as a mouth that does not move.
 */
import {
  MAQAM_IDS,
  ORIGINS,
  PROVIDERS,
  VISEME_IDS,
  isPersonaId,
  type ExpressionTrack,
  type Performance,
  type VisemeCue,
  type VisemeTrack,
} from "./contract";

/** The sample performances shipped with the site. */
export const SAMPLES_INDEX_URL = "/stage/samples/index.json";

/**
 * The address of a demo pack's index.json, or null: a path on this site ("/stage/pack/index.json") or an
 * https address (the Blob store). Anything else is ignored, and the Stage plays the shipped samples.
 */
export function packIndexUrl(raw: string | null | undefined): string | null {
  const text = raw?.trim();
  if (!text) return null;
  if (text.startsWith("/") && !text.startsWith("//")) return text;
  try {
    const url = new URL(text);
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

/** Set NEXT_PUBLIC_STAGE_INDEX_URL at build time to play a demo pack instead of the shipped samples. */
export const PACK_INDEX_URL: string | null = packIndexUrl(process.env.NEXT_PUBLIC_STAGE_INDEX_URL);

export class ManifestError extends Error {
  constructor(
    message: string,
    readonly url?: string,
  ) {
    super(url ? `${message} (${url})` : message);
    this.name = "ManifestError";
  }
}

/** A performance with its links made usable from anywhere on the site. */
export interface StagePerformance extends Performance {
  manifest_url: string;
  audio_src: string;
  visemes_src: string;
  expression_src: string | null;
  /** The unchanged excerpt this was made from (contract 1.2), or null when the manifest has none. */
  original_src: string | null;
}

export interface PerformanceTracks {
  visemes: VisemeTrack;
  expression: ExpressionTrack | null;
}

export type FetchJson = (url: string) => Promise<unknown>;

const PLACEHOLDER_ORIGIN = "http://stage.invalid";

/**
 * Resolve a link found in a manifest against the manifest's own address. Site-relative addresses stay
 * site-relative. Only http(s) links are accepted, so a manifest cannot point the player at anything else.
 */
export function resolveUrl(reference: string, manifestUrl: string): string {
  if (typeof reference !== "string" || reference.trim() === "") throw new ManifestError("empty link", manifestUrl);
  let resolved: URL;
  try {
    resolved = new URL(reference, new URL(manifestUrl, PLACEHOLDER_ORIGIN));
  } catch {
    throw new ManifestError(`cannot resolve "${reference}"`, manifestUrl);
  }
  if (resolved.protocol !== "http:" && resolved.protocol !== "https:") {
    throw new ManifestError(`"${reference}" is not an http(s) link`, manifestUrl);
  }
  return resolved.origin === PLACEHOLDER_ORIGIN ? `${resolved.pathname}${resolved.search}${resolved.hash}` : resolved.href;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}
function oneOf<T extends string>(list: readonly T[], value: unknown): value is T {
  return typeof value === "string" && (list as readonly string[]).includes(value);
}

/** The index lists performance manifests relative to itself; returns their resolved addresses. */
export function parseIndex(value: unknown, indexUrl: string): string[] {
  if (!isRecord(value) || value.schema !== "anyspeed.performance-index/1" || !Array.isArray(value.performances)) {
    throw new ManifestError("not a performance index", indexUrl);
  }
  return value.performances.map((entry) => resolveUrl(entry as string, indexUrl));
}

export function parsePerformance(value: unknown, manifestUrl: string): StagePerformance {
  const fail = (what: string): never => {
    throw new ManifestError(`performance manifest: ${what}`, manifestUrl);
  };
  if (!isRecord(value) || value.schema !== "anyspeed.performance/1") return fail("wrong or missing schema");
  if (typeof value.id !== "string" || value.id === "") fail("no id");
  // Any well-formed id: who is in the cast comes from the persona data, not from a list in the code.
  if (!isPersonaId(value.persona_id)) fail(`"${String(value.persona_id)}" is not a persona id`);
  if (value.maqam_id !== null && !oneOf(MAQAM_IDS, value.maqam_id)) fail(`unknown maqam "${String(value.maqam_id)}"`);
  if (!oneOf(ORIGINS, value.origin)) fail(`unknown origin "${String(value.origin)}"`);
  if (!oneOf(PROVIDERS, value.provider)) fail(`unknown provider "${String(value.provider)}"`);
  if (!isFiniteNumber(value.duration_s) || value.duration_s <= 0) fail("duration_s must be a positive number");
  const source = value.source;
  if (!isRecord(source) || !oneOf(["library", "recording", "sample"] as const, source.kind)) fail("source.kind is missing or unknown");
  if (!isRecord(source) || typeof source.title !== "string" || typeof source.license !== "string") fail("source needs a title and a licence");
  if (typeof value.audio_url !== "string" || typeof value.visemes_url !== "string") fail("audio_url and visemes_url are required");
  // A live or cached voice can only come from ElevenLabs; anything else claiming so is mislabelled.
  const converted = value.origin === "live" || value.origin === "cached";
  if (converted !== (value.provider === "elevenlabs")) fail(`origin "${String(value.origin)}" does not fit provider "${String(value.provider)}"`);
  if (value.warnings !== undefined && !(Array.isArray(value.warnings) && value.warnings.every((w) => typeof w === "string"))) {
    fail("warnings must be a list of sentences");
  }

  if (value.original_url !== undefined && value.original_url !== null && typeof value.original_url !== "string") fail("original_url must be a link or null");

  const performance = value as unknown as Performance;
  return {
    ...performance,
    manifest_url: manifestUrl,
    audio_src: resolveUrl(performance.audio_url, manifestUrl),
    visemes_src: resolveUrl(performance.visemes_url, manifestUrl),
    expression_src: performance.expression_url ? resolveUrl(performance.expression_url, manifestUrl) : null,
    // Older manifests (contract 1.0 and 1.1) have no original; the performance then plays without the comparison.
    original_src: performance.original_url ? resolveUrl(performance.original_url, manifestUrl) : null,
  };
}

export function parseVisemeTrack(value: unknown, url?: string): VisemeTrack {
  const fail = (what: string): never => {
    throw new ManifestError(`viseme track: ${what}`, url);
  };
  if (!isRecord(value) || value.schema !== "anyspeed.visemes/1") return fail("wrong or missing schema");
  if (!isFiniteNumber(value.duration_s) || value.duration_s <= 0) fail("duration_s must be a positive number");
  if (!Array.isArray(value.cues) || value.cues.length === 0) fail("no cues");
  const cues = value.cues as VisemeCue[];
  let previous = -1;
  cues.forEach((cue, i) => {
    if (!isRecord(cue) || !isFiniteNumber(cue.t) || !isFiniteNumber(cue.w) || !oneOf(VISEME_IDS, cue.v)) fail(`cue ${i} is malformed`);
    if (cue.w < 0 || cue.w > 1) fail(`cue ${i} has weight ${cue.w}`);
    if (cue.t <= previous) fail(`cue ${i} is not later than the one before it`);
    previous = cue.t;
  });
  if (cues[0].t !== 0) fail("the first cue is not at 0");
  if (previous >= (value.duration_s as number)) fail("the last cue is at or after the end");
  return value as unknown as VisemeTrack;
}

export function parseExpressionTrack(value: unknown, url?: string): ExpressionTrack {
  const fail = (what: string): never => {
    throw new ManifestError(`expression track: ${what}`, url);
  };
  if (!isRecord(value) || value.schema !== "anyspeed.expression/1") return fail("wrong or missing schema");
  if (!isFiniteNumber(value.hop_s) || value.hop_s <= 0) fail("hop_s must be a positive number");
  if (!Array.isArray(value.energy) || !Array.isArray(value.pitch) || !Array.isArray(value.onsets_s)) fail("energy, pitch and onsets_s are required");
  const { energy, pitch, onsets_s } = value as unknown as ExpressionTrack;
  if (energy.length !== pitch.length) fail("energy and pitch differ in length");
  if (!energy.every(isFiniteNumber)) fail("energy holds a value that is not a number");
  if (!pitch.every((p) => p === null || isFiniteNumber(p))) fail("pitch holds a value that is neither a number nor null");
  if (!onsets_s.every(isFiniteNumber)) fail("onsets_s holds a value that is not a number");
  return value as unknown as ExpressionTrack;
}

export async function fetchJson(url: string): Promise<unknown> {
  const response = await fetch(url);
  if (!response.ok) throw new ManifestError(`HTTP ${response.status}`, url);
  return response.json();
}

export interface LoadedIndex {
  performances: StagePerformance[];
  /** Manifests that could not be used, with the reason. The others still play. */
  failures: { url: string; message: string }[];
}

/** Load an index and every performance it lists. One bad manifest does not take the others down. */
export async function loadIndex(indexUrl: string = SAMPLES_INDEX_URL, get: FetchJson = fetchJson): Promise<LoadedIndex> {
  const urls = parseIndex(await get(indexUrl), indexUrl);
  const settled = await Promise.allSettled(urls.map(async (url) => parsePerformance(await get(url), url)));
  const out: LoadedIndex = { performances: [], failures: [] };
  settled.forEach((result, i) => {
    if (result.status === "fulfilled") out.performances.push(result.value);
    else out.failures.push({ url: urls[i], message: result.reason instanceof Error ? result.reason.message : String(result.reason) });
  });
  return out;
}

export interface LoadedStage extends LoadedIndex {
  /** Which index the performances came from. */
  source: "pack" | "samples";
  /** Set when a pack was asked for and could not be used. */
  packProblem: string | null;
}

/**
 * What the Stage plays without the Studio: the demo pack when one is configured and usable, otherwise
 * the samples shipped with the site. A pack that cannot be reached must not leave the Stage empty.
 */
export async function loadStageIndex(packUrl: string | null = PACK_INDEX_URL, get: FetchJson = fetchJson): Promise<LoadedStage> {
  let packProblem: string | null = null;
  if (packUrl) {
    try {
      const pack = await loadIndex(packUrl, get);
      if (pack.performances.length > 0) return { ...pack, source: "pack", packProblem: null };
      packProblem = "The demo pack has no usable performance.";
    } catch (error) {
      packProblem = `The demo pack could not be loaded: ${error instanceof Error ? error.message : String(error)}`;
    }
  }
  return { ...(await loadIndex(SAMPLES_INDEX_URL, get)), source: "samples", packProblem };
}

/** The mouth track is required; a missing or broken expression track only costs the expressions. */
export async function loadTracks(performance: StagePerformance, get: FetchJson = fetchJson): Promise<PerformanceTracks> {
  const visemes = parseVisemeTrack(await get(performance.visemes_src), performance.visemes_src);
  let expression: ExpressionTrack | null = null;
  if (performance.expression_src) {
    try {
      expression = parseExpressionTrack(await get(performance.expression_src), performance.expression_src);
    } catch {
      expression = null;
    }
  }
  return { visemes, expression };
}

/** Performances of one persona, in the order the index lists them. */
export function performancesFor<T extends Performance>(all: readonly T[], personaId: string): T[] {
  return all.filter((p) => p.persona_id === personaId);
}
