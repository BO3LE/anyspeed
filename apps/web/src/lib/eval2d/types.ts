/** Schema of `public/data/evaluation_matrix.json`, written by `pipeline/eval_speed_pitch.py`. */

export interface ClassicCell {
  top1_hit_rate: number;
  mean_latency_ms?: number;
}

export interface PeakNetCell {
  top1_hit_rate: number;
  /** Mean |estimated − true speed| (×) over correct answers; null when there were none or the clip was too short. */
  speed_mae?: number | null;
  /** Mean |estimated − true pitch| (semitones) over correct answers. */
  pitch_mae_st?: number | null;
  /** Mean estimated speed / pitch over correct answers, for the "Est. …" read-out. */
  speed_est_mean?: number | null;
  pitch_est_mean_st?: number | null;
  mean_latency_ms?: number;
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
  dataset?: { name?: string; tracks?: number; queries_per_cell?: number; note?: string };
  clip_lengths: number[];
  speeds: number[];
  pitch_semitones: number[];
  cells: MatrixCell[];
}

export type Metric2D = "hit" | "speed_mae" | "pitch_mae" | "delta";
export type EngineKey = "classic" | "peaknetfp";
