/**
 * Shared data structures of the persona studio, as the web app sees them.
 *
 * The source of truth is docs/STUDIO_CONTRACT.md. This file mirrors it, together with the Python
 * package in packages/contracts. Change the document first, then both mirrors.
 *
 * Conventions: times in seconds, pitch in Hz, intervals in cents (1200 per octave), levels 0..1.
 */

export const PERSONA_IDS = ["rashed", "layan", "zayn", "nova"] as const;
export type PersonaId = (typeof PERSONA_IDS)[number];

export const MAQAM_IDS = ["nahawand", "hijaz", "rast", "bayati", "saba"] as const;
export type MaqamId = (typeof MAQAM_IDS)[number];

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
}

/** A folder of performances the site can play without the Studio service (index.json). */
export interface PerformanceIndex {
  schema: "anyspeed.performance-index/1";
  /** Paths of performance.json files, relative to the index. */
  performances: string[];
}

/* ---- Studio service (local only), see the HTTP section of the contract ---- */

export interface StudioError {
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
  ledger: { month_cap: number; month_spent: number; live_reserve: number };
}

export interface StudioEstimateRequest {
  persona_id: PersonaId;
  duration_s: number;
  provider?: ProviderName | "auto";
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
  seed?: number;
}

export interface StudioJob {
  id: string;
  status: "queued" | "running" | "done" | "failed";
  /** The stage being worked on: separate, voice, pitch, maqam, mix, visemes. */
  stage: string | null;
  performance: Performance | null;
  error: StudioError["error"] | null;
}
