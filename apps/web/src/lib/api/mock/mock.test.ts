import { describe, expect, it } from "vitest";
import { PAPER_SPEEDS } from "../../speeds";
import { mockIdentify, type MockIdentifyInput } from "./identify";
import { mockTracks } from "./tracks";

function input(over: Partial<MockIdentifyInput>): MockIdentifyInput {
  return {
    durationS: 10,
    sampleRate: 8000,
    rmsDb: -20,
    seed: 1234,
    source: "speedlab",
    truth: null,
    scenario: "auto",
    debug: true,
    ...over,
  };
}

describe("mock identify (contract shape)", () => {
  const track = mockTracks()[3];

  it("stays inside the contract's limits at every paper speed", () => {
    for (const speed of PAPER_SPEEDS) {
      const res = mockIdentify(input({ truth: { track_id: track.id, speed, pitch_st: 0 }, seed: Math.round(speed * 1000) }));
      const { classic, peaknet } = res.engines;
      expect(classic.speed).toBeNull();
      expect(classic.candidates.length).toBeLessThanOrEqual(5);
      expect(peaknet.candidates.length).toBeLessThanOrEqual(5);
      expect(classic.debug!.peaks.length).toBeLessThanOrEqual(800);
      expect(peaknet.debug!.peaks.length).toBeLessThanOrEqual(800);
      expect(classic.debug!.matches.length).toBeLessThanOrEqual(500);
      expect(classic.debug!.histogram.offsets_s.length).toBe(classic.debug!.histogram.counts.length);
      expect(Math.max(...classic.debug!.histogram.counts)).toBe(classic.score);
      expect(classic.matched).toBe(classic.score >= classic.threshold);
      expect(peaknet.matched).toBe(peaknet.score >= peaknet.threshold);
      for (const e of [classic, peaknet]) {
        expect(e.confidence).toBeGreaterThanOrEqual(0);
        expect(e.confidence).toBeLessThanOrEqual(1);
      }
      expect(res.truth).toEqual({ track_id: track.id, speed, pitch_st: 0 });
    }
  });

  it("makes the debug shape depend on speed: Classic aligns at 1× and not at 1.4×", () => {
    const at1 = mockIdentify(input({ truth: { track_id: track.id, speed: 1, pitch_st: 0 } }));
    const at14 = mockIdentify(input({ truth: { track_id: track.id, speed: 1.4, pitch_st: 0 } }));
    expect(at1.engines.classic.matched).toBe(true);
    expect(at14.engines.classic.matched).toBe(false);
    expect(at1.engines.classic.score).toBeGreaterThan(at14.engines.classic.score * 5);
  });

  it("fits a line whose slope is the speed when PeakNetFP matches", () => {
    const res = mockIdentify(input({ truth: { track_id: track.id, speed: 1.4, pitch_st: 0 }, scenario: "peaknet_only" }));
    expect(res.agreement).toBe("peaknet_only");
    expect(res.engines.peaknet.debug!.line!.slope).toBeCloseTo(1.4, 1);
    expect(res.engines.peaknet.speed).toBeCloseTo(1.4, 1);
  });

  it("reports no speed for clips shorter than 5 s", () => {
    const res = mockIdentify(input({ durationS: 3, truth: { track_id: track.id, speed: 1.2, pitch_st: 0 }, scenario: "peaknet_only" }));
    expect(res.engines.peaknet.matched).toBe(true);
    expect(res.engines.peaknet.speed).toBeNull();
    expect(res.engines.peaknet.debug!.line).toBeNull();
  });

  it("derives agreement from the two results", () => {
    expect(mockIdentify(input({ scenario: "both" })).agreement).toBe("both_same");
    expect(mockIdentify(input({ scenario: "none" })).agreement).toBe("none");
    expect(mockIdentify(input({ scenario: "disagree" })).agreement).toBe("disagree");
    expect(mockIdentify(input({ scenario: "classic_only" })).agreement).toBe("classic_only");
    // Silence is never "recognised".
    expect(mockIdentify(input({ rmsDb: -90, source: "mic" })).agreement).toBe("none");
  });

  it("omits debug blocks when asked", () => {
    const res = mockIdentify(input({ debug: false }));
    expect(res.engines.classic.debug).toBeNull();
    expect(res.engines.peaknet.debug).toBeNull();
  });
});
