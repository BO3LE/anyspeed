/**
 * Shared data structures of the persona studio, as the web app sees them.
 *
 * The source of truth is docs/STUDIO_CONTRACT.md. This file mirrors it, together with the Python
 * package in packages/contracts. Change the document first, then both mirrors.
 *
 * Conventions: times in seconds, pitch in Hz, intervals in cents (1200 per octave), levels 0..1.
 */

/**
 * 1.1 and 1.2 only add to 1.0: everything written for 1.0 still type-checks and reads the same.
 * 1.2 adds the list of library songs the Studio may change (`GET /v1/tracks`) and a performance's
 * `original_url`, the unchanged excerpt to compare it with. 1.3 lets a performance request name its
 * tonic as a note (`tonic_note`, one of TONIC_NOTES) instead of in Hz.
 */
export const CONTRACT_VERSION = "1.3";

/** The built-in personas. */
export const PERSONA_IDS = ["rashed", "layan", "zayn", "nova"] as const;
export type BuiltInPersonaId = (typeof PERSONA_IDS)[number];
/**
 * A persona id is a lower-case slug and the name of its folder under personas/, so a new character
 * is a new folder. The built-in ids stay in the type for completion; any other id is a string.
 * List personas from the data (`GET /v1/personas`, a pack's manifests), not from PERSONA_IDS.
 */
export type PersonaId = BuiltInPersonaId | (string & {});
/** The same pattern as PERSONA_ID_PATTERN in the Python mirror. */
export const PERSONA_ID_PATTERN = /^[a-z][a-z0-9-]{1,31}$/;
export function isPersonaId(value: unknown): value is PersonaId {
  return typeof value === "string" && PERSONA_ID_PATTERN.test(value);
}

export const MAQAM_IDS = ["nahawand", "hijaz", "rast", "bayati", "saba"] as const;
export type MaqamId = (typeof MAQAM_IDS)[number];

/**
 * Contract 1.3: the twelve names a tonic may be chosen by, C first (the same list as TONIC_NOTES in
 * the Python mirror). A tonic is a pitch class, so the Studio may put it in any octave.
 */
export const TONIC_NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"] as const;
export type TonicNote = (typeof TONIC_NOTES)[number];

/** Oculus viseme set. A model's morph targets are named `viseme_${id}`. */
export const VISEME_IDS = ["sil", "PP", "FF", "TH", "DD", "kk", "CH", "SS", "nn", "RR", "aa", "E", "I", "O", "U"] as const;
export type VisemeId = (typeof VISEME_IDS)[number];

/**
 * Where a performance's voice came from: `live` (ElevenLabs, just now), `cached` (ElevenLabs, earlier),
 * `local` (no ElevenLabs), `mock` (development data). The page shows it as a badge and never presents
 * `local` or `mock` as a real voice conversion.
 */
export const ORIGINS = ["live", "cached", "local", "mock"] as const;
export type Origin = (typeof ORIGINS)[number];

export const PROVIDERS = ["elevenlabs", "local-dsp", "seed-vc", "mock"] as const;
export type ProviderName = (typeof PROVIDERS)[number];

export type Backing = "full" | "reduced";
export type SourceKind = "library" | "recording" | "sample";

export const MAX_PREVIEW_SECONDS = 15;
export const ELEVENLABS_ATTRIBUTION = "Voice conversion: elevenlabs.io";

/** personas/<id>/persona.json */
export interface Persona {
  schema: "anyspeed.persona/1";
  id: PersonaId;
  name: string;
  style: string;
  voice_brief: string;
  order: number;
  fictional: true;
}

/** `f0_hz[i]` is the pitch at `i * hop_s`; 0 means unvoiced. */
export interface PitchTrack {
  schema: "anyspeed.pitch/1";
  hop_s: number;
  f0_hz: number[];
  rms?: number[];
}

export interface Note {
  start_s: number;
  end_s: number;
  f0_hz: number;
  /** Centre relative to the tonic, not folded into one octave. */
  cents: number | null;
  /** Index of the scale degree it belongs to, when one was assigned. */
  degree: number | null;
}

export interface MaqamSpec {
  schema: "anyspeed.maqam/1";
  id: MaqamId;
  name: string;
  /** Degrees in cents above the tonic, lowest first, within one octave. */
  degrees_cents: number[];
  backing: Backing;
  flavour: string;
}

/** From `t` on, the mouth shape is `v` with weight `w`, until the next cue. */
export interface VisemeCue {
  t: number;
  v: VisemeId;
  w: number;
}

/** Cues are in time order; the first is at 0. */
export interface VisemeTrack {
  schema: "anyspeed.visemes/1";
  duration_s: number;
  cues: VisemeCue[];
}

/**
 * Drives brows, eyes and head. `energy[i]` and `pitch[i]` belong to time `i * hop_s`.
 * `pitch` is the melody relative to the clip's median, in octaves clipped to -1..1; null where unvoiced.
 */
export interface ExpressionTrack {
  schema: "anyspeed.expression/1";
  hop_s: number;
  energy: number[];
  pitch: (number | null)[];
  onsets_s: number[];
}

export interface PerformanceSource {
  kind: SourceKind;
  title: string;
  artist: string | null;
  license: string;
  license_url: string | null;
  /** The library id, for kind "library". */
  track_id: string | null;
  start_s: number;
  duration_s: number;
}

/**
 * performance.json: one playable performance. The `*_url` fields are relative to the manifest's own
 * location unless they are absolute.
 */
export interface Performance {
  schema: "anyspeed.performance/1";
  id: string;
  persona_id: PersonaId;
  maqam_id: MaqamId | null;
  source: PerformanceSource;
  audio_url: string;
  audio_mime: string;
  duration_s: number;
  visemes_url: string;
  expression_url: string | null;
  pitch_url: string | null;
  origin: Origin;
  provider: ProviderName;
  credits_estimated: number | null;
  credits_charged: number | null;
  /** ELEVENLABS_ATTRIBUTION whenever the provider is "elevenlabs". */
  attribution: string | null;
  created_at: string;
  /** In plain words, what could not be done (a skipped step, a fall-back). Absent when there is nothing to say. */
  warnings?: string[];
  /**
   * Contract 1.2: the unchanged excerpt of the source (same start, same length), a file next to the
   * manifest, so the performance can be compared with what it was made from. Absent or null when there is none.
   */
  original_url?: string | null;
  /**
   * Studio field (docs/STUDIO.md section 15, not yet in contract 1.2): where the voice really came from.
   * Optional; absent in older performances and packs. `label` is the one field the Stage reads.
   */
  provenance?: Provenance | null;
}

export const PROVENANCE_LABELS = ["elevenlabs-live", "elevenlabs-cached", "local-dsp", "mock"] as const;
export type ProvenanceLabel = (typeof PROVENANCE_LABELS)[number];

export interface Provenance {
  label: ProvenanceLabel;
  provider?: string | null;
  origin?: string | null;
  /** True for output of a test server on the laptop, never of ElevenLabs. */
  simulated?: boolean;
  [key: string]: unknown;
}

/** A folder of performances the site can play without the Studio service (index.json). */
export interface PerformanceIndex {
  schema: "anyspeed.performance-index/1";
  /** Paths of performance.json files, relative to the index. */
  performances: string[];
}

/* ---- Studio service (local only), see the HTTP section of the contract ---- */

export const STUDIO_ERROR_CODES = [
  "bad_request", "not_found", "unknown_persona", "unknown_maqam", "too_long", "license_forbids_changes",
  "live_disabled", "budget_exceeded", "provider_unavailable", "copyrighted_material", "upload_too_large",
  "internal_error",
] as const;
export type StudioErrorCode = (typeof STUDIO_ERROR_CODES)[number];

export interface StudioError {
  /** `code` is one of STUDIO_ERROR_CODES; it stays a string so that a newer service does not break an older page. */
  error: { code: string; message: string };
}

export interface StudioHealth {
  ok: boolean;
  version: string;
  /** False unless the presenter switched live conversion on for this run. */
  live: boolean;
  providers: Record<ProviderName, { available: boolean; reason: string | null }>;
  /** Which implementation each stage is using, e.g. { separate: "pass-through", maqam: "stand-in" }. */
  stages: Record<string, string>;
}

export interface StudioCredits {
  provider: "elevenlabs";
  live: boolean;
  /** `account`: read from the account; `ledger`: the Studio's own record; `mock`: invented development data. */
  source: "account" | "ledger" | "mock";
  tier: string | null;
  limit: number | null;
  used: number | null;
  remaining: number | null;
  resets_at: string | null;
  /**
   * `presentation` is true when the server was started in presentation mode (STUDIO_PRESENTATION=1),
   * which lets live calls use the reserve. It is a server-side switch: no request can set it.
   */
  ledger: { month_cap: number; month_spent: number; live_reserve: number; presentation?: boolean };
}

export interface StudioEstimateRequest {
  persona_id: PersonaId;
  duration_s: number;
  provider?: ProviderName | "auto";
  /** With a source the estimate looks at the real excerpt, so `cached` is exact; without one it is always false. */
  source?: StudioPerformanceRequest["source"];
  start_s?: number;
  seed?: number;
  /** Default true: an estimate answers "what would this cost if I agreed?". */
  allow_live?: boolean;
  allow_long?: boolean;
}

export interface StudioEstimate {
  provider: ProviderName;
  credits: number;
  /** True when an identical request is already in the cache and would cost nothing. */
  cached: boolean;
  allowed: boolean;
  reason: string | null;
}

export interface StudioPerformanceRequest {
  persona_id: PersonaId;
  maqam_id?: MaqamId | null;
  source: { kind: SourceKind; track_id?: string; upload_id?: string };
  start_s?: number;
  /** At most MAX_PREVIEW_SECONDS unless `allow_long` is set. */
  duration_s?: number;
  provider?: ProviderName | "auto";
  /** Must be true for a request that may spend credits; the default never does. */
  allow_live?: boolean;
  allow_long?: boolean;
  tonic_hz?: number | null;
  /** Contract 1.3: the tonic as a note name; send it or `tonic_hz`, not both. */
  tonic_note?: TonicNote | null;
  seed?: number;
}

/**
 * Contract 1.2, `GET /v1/tracks`: one library song the Studio may change. Songs whose licence forbids
 * changed versions, or could not be verified, are never listed.
 */
export interface StudioTrack {
  id: string;
  title: string;
  artist: string | null;
  genre: string | null;
  license: string;
  license_url: string | null;
  /** Length of the song's preview clip, the only audio the Studio has of it. */
  duration_s: number;
  /** The preview clip, a path relative to the Studio's address (`/v1/tracks/{id}/audio`). Served from the laptop. */
  audio_url: string;
  /** Where the singing is in the clip, measured once by the Studio; null when the song was not measured. */
  singing: TrackSinging | null;
}

/** The 15 seconds of a preview clip that hold the most singing. */
export interface TrackSinging {
  start_s: number;
  /** The part of those seconds that is sung, 0..1. */
  sung: number;
  /** The part of their energy that is in the separated voice, 0..1. */
  share: number;
}

export interface StudioTrackList {
  tracks: StudioTrack[];
  /** How many songs may be changed: the length of `tracks`. */
  eligible: number;
  /** How many songs the library holds, eligible or not. */
  total: number;
}

export interface StudioJob {
  id: string;
  status: "queued" | "running" | "done" | "failed";
  /** The stage being worked on: separate, voice, pitch, maqam, mix, visemes. */
  stage: string | null;
  performance: Performance | null;
  error: StudioError["error"] | null;
  /** What the job could not do as asked, e.g. why it fell back to a local voice. Absent when there is nothing to say. */
  warnings?: string[];
}
