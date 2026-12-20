/**
 * Mock of POST /v1/identify. Builds a full IdentifyResponse, including debug
 * blocks whose shape depends on the playback speed:
 *  - Classic: at 1× its matches pile up on a slope-1 diagonal and one tall
 *    histogram bin; away from 1× only a few hashes survive, on a tilted line.
 *  - PeakNetFP: segment matches follow a line whose slope is the speed.
 */
import type {
  Agreement,
  Candidate,
  ClassicDebug,
  ClipSource,
  EngineResult,
  IdentifyResponse,
  PeakNetDebug,
  Track,
} from "../types";
import { classicSurvival, clamp01, MIN_SPEED_ESTIMATE_S, peaknetHitRate } from "./model";
import { between, gaussian, mulberry32, pick, round, type Rand } from "./rng";
import { mockTracks } from "./tracks";

export type MockScenario =
  | "auto"
  | "both"
  | "peaknet_only"
  | "classic_only"
  | "disagree"
  | "none";

export interface MockIdentifyInput {
  durationS: number;
  sampleRate: number;
  rmsDb: number;
  seed: number;
  source: ClipSource;
  truth: { track_id: string; speed: number; pitch_st: number } | null;
  scenario: MockScenario;
  debug: boolean;
}

const CLASSIC_THRESHOLD = 10;
const PEAKNET_THRESHOLD = 0.6;
const HIST_BIN_S = 0.1;

/** A fake constellation: peaks cluster on "notes" and on beats. Faster clips have denser beats. */
function makePeaks(
  rand: Rand,
  durationS: number,
  speed: number,
  count: number,
): [number, number, number][] {
  const notes: number[] = [];
  for (let i = 0; i < 10; i++) notes.push(110 * 2 ** between(rand, 0, 5));
  const beat = 0.5 / speed;
  const phase = rand() * beat;
  const peaks: [number, number, number][] = [];
  for (let i = 0; i < count; i++) {
    let t =
      rand() < 0.55
        ? phase + Math.floor(rand() * (durationS / beat)) * beat + gaussian(rand) * 0.025
        : rand() * durationS;
    t = Math.min(durationS, Math.max(0, t));
    const f =
      rand() < 0.6
        ? pick(rand, notes) * (1 + gaussian(rand) * 0.006)
        : 80 * 2 ** between(rand, 0, 5.6);
    const fClamped = Math.min(3950, Math.max(60, f));
    const amp = clamp01(0.25 + 0.75 * rand() ** 1.5 - fClamped / 16000);
    peaks.push([round(t, 3), Math.round(fClamped), round(amp, 2)]);
  }
  peaks.sort((a, b) => a[0] - b[0]);
  return peaks;
}

function histogramOf(matches: [number, number][], binS: number) {
  if (matches.length === 0) return { bin_s: binS, offsets_s: [], counts: [] };
  let lo = Infinity;
  let hi = -Infinity;
  for (const [tq, ts] of matches) {
    const o = ts - tq;
    if (o < lo) lo = o;
    if (o > hi) hi = o;
  }
  const first = Math.floor(lo / binS);
  const bins = Math.max(1, Math.floor(hi / binS) - first + 1);
  const counts = new Array<number>(bins).fill(0);
  for (const [tq, ts] of matches) {
    counts[Math.min(bins - 1, Math.floor((ts - tq) / binS) - first)]++;
  }
  const offsets = counts.map((_, i) => round((first + i) * binS, 2));
  return { bin_s: binS, offsets_s: offsets, counts };
}

function otherCandidates(
  rand: Rand,
  exclude: Set<string>,
  n: number,
  topScore: number,
  integer: boolean,
): Candidate[] {
  const tracks = mockTracks();
  const out: Candidate[] = [];
  let score = topScore;
  while (out.length < n) {
    const t = pick(rand, tracks);
    if (exclude.has(t.id)) continue;
    exclude.add(t.id);
    score *= between(rand, 0.55, 0.9);
    out.push({
      track_id: t.id,
      title: t.title,
      artist: t.artist,
      score: integer ? Math.max(1, Math.round(score)) : round(score, 3),
    });
  }
  return out;
}

function toCandidate(track: Track, score: number): Candidate {
  return { track_id: track.id, title: track.title, artist: track.artist, score };
}

function runClassic(
  rand: Rand,
  input: MockIdentifyInput,
  target: Track | null,
  speed: number,
  peaks: [number, number, number][],
): EngineResult<ClassicDebug> {
  const d = input.durationS;
  const songOffset = target ? between(rand, 1, Math.max(1.5, target.duration_s - d * speed - 1)) : 0;
  const matches: [number, number][] = [];

  if (target) {
    // Hashes that survive and still line up (drifting with the speed).
    const nDiag = Math.round(d * 16 * classicSurvival(speed) * between(rand, 0.8, 1.2));
    for (let i = 0; i < nDiag; i++) {
      const tq = rand() * d;
      matches.push([round(tq, 3), round(songOffset + speed * tq + gaussian(rand) * 0.012, 3)]);
    }
    // A thin trail of accidental survivors along the tilted line.
    const nTilt = Math.round(d * 2.2 * Math.exp(-((Math.log2(speed) / 0.7) ** 2)) * (1 - classicSurvival(speed)));
    for (let i = 0; i < nTilt; i++) {
      const tq = rand() * d;
      matches.push([round(tq, 3), round(songOffset + speed * tq + gaussian(rand) * 0.08, 3)]);
    }
  }
  // Random hash collisions.
  const nNoise = Math.round(between(rand, 8, 16) + d);
  for (let i = 0; i < nNoise; i++) {
    matches.push([round(rand() * d, 3), round(rand() * 29, 3)]);
  }
  matches.sort((a, b) => a[0] - b[0]);

  const histogram = histogramOf(matches, HIST_BIN_S);
  let score = 0;
  let bestBin = 0;
  histogram.counts.forEach((c, i) => {
    if (c > score) {
      score = c;
      bestBin = i;
    }
  });
  const matched = target !== null && score >= CLASSIC_THRESHOLD;
  const best = target ?? pick(rand, mockTracks());
  const exclude = new Set([best.id]);
  const nHashes = Math.round(peaks.length * 9.5);

  return {
    engine: "classic",
    matched,
    track: best,
    score,
    threshold: CLASSIC_THRESHOLD,
    confidence: round(clamp01(score / (CLASSIC_THRESHOLD * 4)), 3),
    speed: null,
    pitch_st: null,
    pitch_search: null,
    offset_s: matched ? round(histogram.offsets_s[bestBin] + HIST_BIN_S / 2, 2) : null,
    latency_ms: Math.round(between(rand, 7, 19)),
    candidates: [toCandidate(best, score), ...otherCandidates(rand, exclude, 4, Math.max(2, score * 0.5), true)],
    debug: input.debug
      ? {
          n_peaks: peaks.length,
          n_hashes: nHashes,
          n_hash_hits: Math.round(matches.length * between(rand, 2.5, 4)),
          peaks: peaks.map(([t, f]) => [t, f]),
          matches,
          histogram,
        }
      : null,
  };
}

function fitLine(points: [number, number, number][]): { slope: number; intercept_s: number } | null {
  if (points.length < 2) return null;
  let sw = 0, sx = 0, sy = 0, sxx = 0, sxy = 0;
  for (const [x, y, w] of points) {
    sw += w; sx += w * x; sy += w * y; sxx += w * x * x; sxy += w * x * y;
  }
  const denom = sw * sxx - sx * sx;
  if (Math.abs(denom) < 1e-9) return null;
  const slope = (sw * sxy - sx * sy) / denom;
  return { slope, intercept_s: (sy - slope * sx) / sw };
}

function runPeakNet(
  rand: Rand,
  input: MockIdentifyInput,
  target: Track | null,
  speed: number,
  peaks: [number, number, number][],
  wrongTrack: Track | null,
): EngineResult<PeakNetDebug> {
  const d = input.durationS;
  const nSegments = Math.max(1, Math.floor((d - 1) / 0.5) + 1);
  const matches: [number, number, number][] = [];
  const inliers: [number, number, number][] = [];
  const best = target ?? wrongTrack ?? pick(rand, mockTracks());
  const quality = target ? clamp01(0.9 - 0.05 * Math.abs(Math.log2(speed)) ** 1.5) : 0.5;

  if (target) {
    const songOffset = between(rand, 1, Math.max(1.5, target.duration_s - d * speed - 1));
    for (let i = 0; i < nSegments; i++) {
      const tq = i * 0.5;
      // Song segments sit on a 0.5 s grid, which makes the trace a staircase.
      const ideal = songOffset + speed * tq;
      const ts = Math.round(ideal / 0.5) * 0.5;
      if (rand() < 0.93) {
        const sim = clamp01(quality + gaussian(rand) * 0.04);
        const m: [number, number, number] = [tq, ts, round(sim, 3)];
        matches.push(m);
        inliers.push(m);
        if (rand() < 0.45) {
          matches.push([tq, ts + (rand() < 0.5 ? 0.5 : -0.5), round(clamp01(sim - between(rand, 0.08, 0.2)), 3)]);
        }
      }
      if (rand() < 0.12) {
        matches.push([tq, round(Math.floor(rand() * 58) * 0.5, 1), round(between(rand, 0.4, 0.58), 3)]);
      }
    }
  } else {
    const n = Math.max(2, Math.round(nSegments * 0.4));
    for (let i = 0; i < n; i++) {
      matches.push([
        Math.floor(rand() * nSegments) * 0.5,
        Math.floor(rand() * 58) * 0.5,
        round(between(rand, wrongTrack ? 0.58 : 0.38, wrongTrack ? 0.7 : 0.56), 3),
      ]);
    }
    matches.sort((a, b) => a[0] - b[0]);
  }

  // Contract: no speed estimate (and no fitted line) for clips shorter than 5 s.
  const line = target && d >= MIN_SPEED_ESTIMATE_S ? fitLine(inliers) : null;
  const meanSim = matches.length
    ? matches.reduce((s, m) => s + m[2], 0) / matches.length
    : 0;
  const score = round(target ? Math.max(meanSim, PEAKNET_THRESHOLD + 0.04) : wrongTrack ? Math.max(meanSim, PEAKNET_THRESHOLD + 0.01) : Math.min(meanSim, PEAKNET_THRESHOLD - 0.05), 3);
  const matched = score >= PEAKNET_THRESHOLD;
  const exclude = new Set([best.id]);

  return {
    engine: "peaknet",
    matched,
    track: best,
    score,
    threshold: PEAKNET_THRESHOLD,
    confidence: round(clamp01((score - 0.3) / 0.6), 3),
    speed: line ? round(line.slope, 3) : null,
    // Same >= 5 s rule as the speed; the mock just adds a little noise to the truth.
    pitch_st: line ? round((input.truth?.pitch_st ?? 0) + gaussian(rand) * 0.25, 1) : null,
    pitch_search: null, // the mock has no pitch search
    offset_s: line ? round(Math.max(0, line.intercept_s), 2) : null,
    latency_ms: Math.round(between(rand, 58, 124)),
    candidates: [toCandidate(best, score), ...otherCandidates(rand, exclude, 4, score * 0.9, false)],
    debug: input.debug
      ? {
          n_segments: nSegments,
          n_peaks: 256,
          peaks,
          matches,
          line: line
            ? { slope: round(line.slope, 4), intercept_s: round(line.intercept_s, 3) }
            : null,
        }
      : null,
  };
}

export function mockIdentify(input: MockIdentifyInput): IdentifyResponse {
  const rand = mulberry32(input.seed);
  const tracks = mockTracks();
  const d = input.durationS;

  // What is "really" in the clip.
  let truthTrack: Track | null;
  let speed: number;
  if (input.truth) {
    truthTrack = tracks.find((t) => t.id === input.truth!.track_id) ?? null;
    speed = input.truth.speed;
  } else if (input.scenario === "none" || (input.scenario === "auto" && input.rmsDb < -55)) {
    truthTrack = null; // silence, or a song that is not in the library
    speed = 1;
  } else {
    truthTrack = pick(rand, tracks);
    speed = pick(rand, [1, 1, 1, 0.8, 0.9, 1.2, 1.35, 1.5]);
    if (input.scenario === "auto" && rand() < 0.12) truthTrack = null;
  }

  // Forced outcomes (mock-only `?mock_scenario=` switch, used for screenshots/tests).
  let classicTarget = truthTrack;
  let peaknetTarget = truthTrack;
  let classicSpeed = speed;
  let peaknetWrong: Track | null = null;
  switch (input.scenario) {
    case "both":
      if (!input.truth) speed = classicSpeed = 1;
      classicSpeed = 1;
      break;
    case "peaknet_only":
      if (!input.truth) speed = 1.35;
      classicSpeed = speed === 1 ? 1.35 : speed;
      break;
    case "classic_only":
      classicSpeed = 1;
      peaknetTarget = null;
      break;
    case "disagree":
      classicSpeed = 1;
      peaknetTarget = null;
      peaknetWrong = pick(rand, tracks.filter((t) => t.id !== truthTrack?.id));
      break;
    case "none":
      classicTarget = null;
      peaknetTarget = null;
      break;
    default: {
      // "auto": PeakNetFP occasionally misses, the way the eval curves say it does.
      if (peaknetTarget && rand() > peaknetHitRate(speed, Math.min(10, d), input.truth?.pitch_st ?? 0)) {
        peaknetTarget = null;
        if (rand() < 0.4) peaknetWrong = pick(rand, tracks.filter((t) => t.id !== truthTrack?.id));
      }
    }
  }

  // Classic's (f1, f2, Δt) hashes need the frequencies to stay put, too.
  if ((input.truth?.pitch_st ?? 0) !== 0 && input.scenario === "auto") classicSpeed *= 1.3;

  const nPeaks = Math.min(800, Math.round(d * 60));
  const peaks = makePeaks(rand, d, speed, nPeaks);
  const classicPeaks = peaks.filter((_, i) => i % 2 === 0);

  const classic = runClassic(rand, input, classicTarget, classicSpeed, classicPeaks);
  const peaknet = runPeakNet(rand, input, peaknetTarget, speed, peaks, peaknetWrong);

  let agreement: Agreement;
  if (classic.matched && peaknet.matched) {
    agreement = classic.track?.id === peaknet.track?.id ? "both_same" : "disagree";
  } else if (peaknet.matched) agreement = "peaknet_only";
  else if (classic.matched) agreement = "classic_only";
  else agreement = "none";

  const decode = Math.round(between(rand, 2, 6));
  return {
    id: `run_${input.seed.toString(36)}${Math.floor(rand() * 1e6).toString(36)}`,
    created_at: new Date().toISOString(),
    clip: {
      duration_s: round(d, 2),
      sample_rate: input.sampleRate,
      rms_db: Number.isFinite(input.rmsDb) ? round(input.rmsDb, 1) : -120,
      source: input.source,
    },
    truth: input.truth,
    engines: { classic, peaknet },
    agreement,
    timing_ms: {
      decode,
      classic: classic.latency_ms,
      peaknet: peaknet.latency_ms,
      total: decode + classic.latency_ms + peaknet.latency_ms + 1,
    },
  };
}
