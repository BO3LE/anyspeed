/** Schema of `public/data/evaluation_matrix.json`, written by `pipeline/eval_speed_pitch.py`. */

export interface ClassicCell {
  /** The right track ranked first, whatever its score (the paper's metric). */
  top1_hit_rate: number;
  /** The right track ranked first and reported as found: what a visitor sees. */
  found_rate?: number;
  /** A wrong track reported as found. */
  false_accept_rate?: number;
  mean_latency_ms?: number;
}

export interface PeakNetCell extends ClassicCell {
  /** Top-1 hit rate of the plain pass alone: PeakNetFP as published, without AnySpeed's pitch search. */
  plain_top1_hit_rate?: number;
  /** ... and how often that pass alone reports the right track, or a wrong one, as found. */
  plain_found_rate?: number;
  plain_false_accept_rate?: number;
  /** Mean number of passes per query; 1 = the plain pass only. */
  mean_passes?: number;
  /** Mean |estimated − true speed| (×) over found answers; absent when there were none or the clip was too short. */
  speed_mae?: number | null;
  /** Mean |estimated − true pitch| (semitones) over found answers. */
  pitch_mae_st?: number | null;
  /** Mean estimated speed / pitch over found answers, for the "Est. …" read-out. */
  speed_est_mean?: number | null;
  pitch_est_mean_st?: number | null;
}

/** The pitch search the PeakNetFP numbers were measured with (index_meta.json → thresholds.pitch_search); null = off. */
export interface MatrixPitchSearch {
  hypotheses_st?: number[];
  min_seconds?: number;
  margin?: number;
  target_false_positive_rate?: number;
}

export interface MatrixCell {
  speed: number;
  pitch_st: number;
  clip_len_s: number;
  /** pitch_st ≈ round(12·log2(speed)): what a record or tape does ("Nightcore / Slowed + Reverb"). */
  is_resampled: boolean;
  classic: ClassicCell;
  peaknetfp: PeakNetCell;
}

export interface EvalMatrix2D {
  generated_at?: string;
  dataset?: { name?: string; tracks?: number; queries_per_cell?: number; note?: string; pitch_search?: MatrixPitchSearch | null };
  clip_lengths: number[];
  speeds: number[];
  pitch_semitones: number[];
  cells: MatrixCell[];
}

/** "plain" = top-1 without the pitch search: both papers' methods as published. */
export type Metric2D = "hit" | "found" | "plain" | "speed_mae" | "pitch_mae" | "delta";
export type RateMetric = "hit" | "found" | "plain";
export type EngineKey = "classic" | "peaknetfp";
