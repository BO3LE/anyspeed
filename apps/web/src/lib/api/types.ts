/**
 * Types for the AnySpeed Recognition API, contract v1.
 * Mirrors docs/API_CONTRACT.md — that file is the source of truth.
 */

export type EngineName = "classic" | "peaknet";
export type ClipSource = "mic" | "file" | "speedlab";
export type Agreement =
  | "both_same"
  | "peaknet_only"
  | "classic_only"
  | "disagree"
  | "none";

export interface Track {
  id: string;
  title: string;
  artist: string;
  album: string | null;
  genre: string | null;
  duration_s: number;
  license: { name: string; url: string | null };
  fma_url: string | null;
  audio_url: string | null;
}

export interface Candidate {
  track_id: string;
  title: string;
  artist: string;
  score: number;
}

export interface ClassicDebug {
  n_peaks: number;
  n_hashes: number;
  n_hash_hits: number;
  /** [t_s, f_hz] */
  peaks: [number, number][];
  /** [t_query_s, t_song_s] */
  matches: [number, number][];
  histogram: { bin_s: number; offsets_s: number[]; counts: number[] };
}

export interface PeakNetDebug {
  n_segments: number;
  n_peaks: number;
  /** [t_s, f_hz, amplitude 0..1] */
  peaks: [number, number, number][];
  /** [t_query_s, t_song_s, similarity] */
  matches: [number, number, number][];
  line: { slope: number; intercept_s: number } | null;
}

/**
 * How PeakNetFP reached its result when AnySpeed's pitch search is on (not part of the paper):
 * the plain pass first, then the same clip with a pitch shift undone, for several shifts.
 */
export interface PitchSearch {
  /** The pitch shifts (semitones) that were undone and tried, in order; [0] = only the plain pass. */
  tried_st: number[];
  /** The one this result comes from; 0 = the plain pass. */
  chosen_st: number;
  /** What the plain pass alone gave: PeakNetFP as published. */
  plain: { track_id: string | null; score: number; matched: boolean };
}

export interface EngineResult<D = ClassicDebug | PeakNetDebug> {
  engine: EngineName;
  matched: boolean;
  track: Track | null;
  score: number;
  threshold: number;
  confidence: number;
  /** Estimated playback speed. Classic: always null. PeakNetFP: null for clips shorter than 5 s. */
  speed: number | null;
  /**
   * Estimated pitch offset in semitones against the library recording (+2 = two semitones higher).
   * Classic: always null. PeakNetFP: null for clips shorter than 5 s or when the API has no pitch profiles.
   */
  pitch_st: number | null;
  /** PeakNetFP only, and only when the API has the search calibrated. Absent in runs saved before it existed. */
  pitch_search?: PitchSearch | null;
  offset_s: number | null;
  latency_ms: number;
  candidates: Candidate[];
  debug: D | null;
}

export interface IdentifyResponse {
  id: string;
  created_at: string;
  clip: {
    duration_s: number;
    sample_rate: number;
    rms_db: number;
    source: ClipSource;
  };
  truth: { track_id: string; speed: number; pitch_st: number } | null;
  engines: {
    classic: EngineResult<ClassicDebug>;
    peaknet: EngineResult<PeakNetDebug>;
  };
  agreement: Agreement;
  timing_ms: { decode: number; classic: number; peaknet: number; total: number };
}

export interface HealthResponse {
  status: string;
  version: string;
  engines: {
    classic: { ready: boolean; tracks: number; hashes: number };
    peaknet: {
      ready: boolean;
      tracks: number;
      segments: number;
      index: string;
      params: number;
    };
  };
}

export interface TracksResponse {
  total: number;
  genres: string[];
  items: Track[];
}

export interface TracksQuery {
  q?: string;
  genre?: string;
  limit?: number;
  offset?: number;
}

export interface HistoryEngineSummary {
  matched: boolean;
  track_id: string | null;
  title: string | null;
  artist: string | null;
  score: number;
  speed: number | null;
  /** Absent in runs saved before pitch support. */
  pitch_st?: number | null;
  latency_ms: number;
}

export interface HistoryItem {
  id: string;
  created_at: string;
  source: ClipSource;
  duration_s: number;
  truth: { track_id: string; speed: number; pitch_st?: number } | null;
  classic: HistoryEngineSummary;
  peaknet: HistoryEngineSummary;
}

export interface HistoryResponse {
  persistent: boolean;
  items: HistoryItem[];
}

/** `matrix[lengthIndex][speedIndex]`; a value is null when it does not apply. */
export type EvalMatrix = (number | null)[][];

export interface EvalEngine {
  /** Top-1 hit rate (the paper's metric): right track ranked first, whatever the score. */
  hit_rate: EvalMatrix;
  /** Right track ranked first AND its score cleared the threshold — what the app reports as "found". */
  found_rate?: EvalMatrix;
  /** A wrong track was reported as found. */
  false_accept_rate?: EvalMatrix;
  threshold?: number;
  queries?: EvalMatrix;
}

export interface EvalPeakNetEngine extends EvalEngine {
  /** Mean absolute error of the speed estimate (in ×). null for clips shorter than 5 s. */
  speed_mae?: EvalMatrix;
  /** Share of correct answers whose speed estimate is within 5 % of the truth. */
  speed_within_5pct?: EvalMatrix;
  /**
   * Present when AnySpeed's pitch search was calibrated in this run. The found, false-accept and
   * unknown-song rates above then include it; hit_rate stays the plain network's top-1 rate.
   */
  pitch_search?: EvalPitchSearch;
}

export interface EvalPitchSearch {
  hypotheses_st: number[];
  min_seconds: number;
  clear_lead: number;
  target_false_positive_rate: number;
  /** The search margin per clip length; null where clips are too short to be searched. */
  margin_by_length: (number | null)[];
  /** Share of these (speed-only) queries the search ran for. */
  searched_rate: EvalMatrix;
  /** The rates without the search: the plain network and its decision rule. */
  plain_found_rate: EvalMatrix;
  plain_false_accept_rate: EvalMatrix;
  plain_unknown_song_accept_rate: EvalMatrix;
  /** Songs not in the library that only the search reports as found. */
  extra_unknown_song_accept_rate: EvalMatrix;
  unknown_queries: number[][];
}

export interface EvalResponse {
  generated_at: string;
  dataset: {
    name: string;
    tracks: number;
    queries_per_cell: number;
    stretch_tool: string;
    stretched_audio?: string;
    database?: string;
  };
  speeds: number[];
  lengths_s: number[];
  engines: { classic: EvalEngine; peaknet: EvalPeakNetEngine };
  thresholds?: { classic: number; peaknet: number };
  paper: { reference?: string; note?: string; claims: { text: string; source: string }[] };
}

export interface StatsResponse {
  tracks: number;
  hours_indexed: number;
  segments: number;
  hashes: number;
  model_params: number;
  embedding_dim: number;
  /** Contract says number; the API sends null when no run store is configured. */
  runs_total: number | null;
}

export interface IdentifyParams {
  source: ClipSource;
  clientId?: string;
  debug?: boolean;
  engines?: EngineName[];
  trueTrackId?: string;
  trueSpeed?: number;
  /** Speed Lab: the known pitch shift in semitones. */
  truePitchSt?: number;
  signal?: AbortSignal;
}
