import { describe, expect, it } from "vitest";
import {
  buildIndex,
  cellAt,
  deltaColor,
  describeCell,
  formatCellValue,
  hasPlain,
  heatColor,
  isRate,
  overallPitchMae,
  parseMatrix,
  pitchTolerance,
  resampledAverage,
  scaleMax,
  valueOf,
} from "./logic";
import type { EvalMatrix2D, MatrixCell } from "./types";

// A tiny hand-made matrix: only to exercise the maths, never shown anywhere.
const cell = (speed: number, pitch: number, c: number, p: number, extra: Partial<MatrixCell["peaknetfp"]> = {}): MatrixCell => ({
  speed,
  pitch_st: pitch,
  clip_len_s: 10,
  is_resampled: pitch === Math.round(12 * Math.log2(speed)),
  classic: { top1_hit_rate: c },
  peaknetfp: { top1_hit_rate: p, ...extra },
});

const data: EvalMatrix2D = {
  clip_lengths: [10],
  speeds: [1, 1.4],
  pitch_semitones: [-2, -1, 0, 1, 2, 3],
  cells: [
    cell(1, -2, 0, 0.9, { pitch_mae_st: 0.2 }),
    cell(1, -1, 0, 0.95, { pitch_mae_st: 0.1 }),
    cell(1, 0, 1, 1, { pitch_mae_st: 0, speed_mae: 0.004 }),
    cell(1, 1, 0, 0.9),
    cell(1, 2, 0, 0.85),
    cell(1, 3, 0, 0.4),
    cell(1.4, 2, 0, 0.88, { speed_mae: 0.014, pitch_mae_st: 0.28, speed_est_mean: 1.39, pitch_est_mean_st: 2.1 }),
    cell(1.4, 6, 0, 0.5),
  ],
};

describe("eval2d logic", () => {
  const index = buildIndex(data);

  it("looks cells up and reads metrics", () => {
    const c = cellAt(index, 10, 1.4, 2)!;
    expect(valueOf(c, "classic", "hit")).toBe(0);
    expect(valueOf(c, "peaknetfp", "hit")).toBe(0.88);
    expect(valueOf(c, "peaknetfp", "delta")).toBeCloseTo(0.88);
    expect(valueOf(c, "peaknetfp", "speed_mae")).toBe(0.014);
    expect(valueOf(c, "classic", "speed_mae")).toBeNull(); // Classic estimates nothing
    expect(cellAt(index, 10, 2, 2)).toBeNull();
  });

  it("finds the pitch-only tolerance at 1× (≥ 80 %)", () => {
    expect(pitchTolerance(data, index, 10, "peaknetfp")).toEqual([-2, 2]);
    expect(pitchTolerance(data, index, 10, "classic")).toEqual([0, 0]); // Classic holds at 0 st only
  });

  it("averages the resampled diagonal and the pitch error", () => {
    expect(data.cells.filter((c) => c.is_resampled).length).toBe(2); // (1, 0) and (1.4, 6)
    expect(resampledAverage(data, 10, "peaknetfp")?.mean).toBeCloseTo(0.75);
    expect(overallPitchMae(data, 10)?.cells).toBe(4);
    expect(overallPitchMae(data, 10)?.mean).toBeCloseTo((0.2 + 0.1 + 0 + 0.28) / 4, 5);
  });

  it("scales errors by the largest value present", () => {
    expect(scaleMax(data, 10, "hit")).toBe(1);
    expect(scaleMax(data, 10, "speed_mae")).toBe(0.014);
  });

  it("uses the specified colour stops", () => {
    expect(heatColor("classic", 0).toLowerCase()).toBe("#ffffff");
    expect(heatColor("classic", 0.5).toLowerCase()).toBe("#f9d8e6");
    expect(heatColor("classic", 1).toLowerCase()).toBe("#e05a94");
    expect(heatColor("peaknetfp", 0.5).toLowerCase()).toBe("#d6ebf2");
    expect(heatColor("peaknetfp", 1).toLowerCase()).toBe("#7ed957");
    expect(deltaColor(0).toLowerCase()).toBe("#ffffff");
  });

  it("formats cells and the detail line", () => {
    expect(formatCellValue("hit", 0.884)).toBe("88");
    expect(formatCellValue("delta", -0.3)).toBe("-30");
    expect(formatCellValue("speed_mae", 0.014)).toBe(".014");
    expect(formatCellValue("pitch_mae", 0.28)).toBe(".28");
    expect(describeCell(cellAt(index, 10, 1.4, 2)!)).toBe(
      "At 1.4× speed & +2 st (10s clip): Classic 0.0% vs. PeakNetFP 88.0% · Est. Speed 1.39× · Est. Pitch +2.1 st",
    );
  });

  it("rejects malformed files", () => {
    expect(parseMatrix(null)).toBeNull();
    expect(parseMatrix({ clip_lengths: [], speeds: [1], pitch_semitones: [0], cells: [] })).toBeNull();
    expect(parseMatrix(data)?.cells.length).toBe(data.cells.length);
  });
});

describe("eval2d logic with the pitch search", () => {
  // PeakNetFP's own numbers include the search; plain_top1_hit_rate is the network without it.
  const searched: EvalMatrix2D = {
    ...data,
    cells: [
      cell(1, -1, 0, 1, { plain_top1_hit_rate: 1, found_rate: 0.98, false_accept_rate: 0 }),
      cell(1, 0, 1, 1, { plain_top1_hit_rate: 1, found_rate: 1, false_accept_rate: 0 }),
      cell(1, 1, 0, 1, { plain_top1_hit_rate: 0.99, found_rate: 0.97, false_accept_rate: 0 }),
      cell(1, 2, 0, 0.98, { plain_top1_hit_rate: 0.6, found_rate: 0.95, false_accept_rate: 0.01 }),
      cell(1, 3, 0, 0.97, { plain_top1_hit_rate: 0.12, found_rate: 0.93, false_accept_rate: 0.02, mean_passes: 7.8 }),
    ],
  };
  const index = buildIndex(searched);

  it("knows which metrics are rates and whether the file has the plain network", () => {
    expect(isRate("hit") && isRate("found") && isRate("plain")).toBe(true);
    expect(isRate("delta") || isRate("speed_mae") || isRate("pitch_mae")).toBe(false);
    expect(hasPlain(searched)).toBe(true);
    expect(hasPlain(data)).toBe(false);
  });

  it("reads the found rate and the plain top-1 rate", () => {
    const c = cellAt(index, 10, 1, 3);
    expect(valueOf(c, "peaknetfp", "hit")).toBe(0.97);
    expect(valueOf(c, "peaknetfp", "found")).toBe(0.93);
    expect(valueOf(c, "peaknetfp", "plain")).toBe(0.12);
    expect(valueOf(c, "classic", "plain")).toBe(0); // no search: Classic's plain result is its result
    expect(valueOf(c, "classic", "found")).toBeNull(); // not in this file
    expect(formatCellValue("found", 0.93)).toBe("93");
    expect(scaleMax(searched, 10, "plain")).toBe(1);
  });

  it("gives null for the new metrics on a file written before the search", () => {
    const c = cellAt(buildIndex(data), 10, 1, 2);
    expect(valueOf(c, "peaknetfp", "found")).toBeNull();
    expect(valueOf(c, "peaknetfp", "plain")).toBeNull();
  });

  it("compares the pitch tolerance with and without the search", () => {
    expect(pitchTolerance(searched, index, 10, "peaknetfp")).toEqual([-1, 3]);
    expect(pitchTolerance(searched, index, 10, "peaknetfp", 1, 0.8, "plain")).toEqual([-1, 1]);
    expect(pitchTolerance(searched, index, 10, "peaknetfp", 1, 0.8, "found")).toEqual([-1, 3]);
  });
});
