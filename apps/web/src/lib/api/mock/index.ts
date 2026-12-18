/**
 * In-browser mock of the AnySpeed API (contract v1).
 *
 * Only loaded when NEXT_PUBLIC_API_MOCK === "1" (see ../client.ts). Every
 * endpoint of docs/API_CONTRACT.md is implemented with plausible, clearly
 * invented data so the UI can be developed before the real API exists.
 *
 * Mock-only switch for tests/screenshots: add `?mock_scenario=` to the page URL
 *   both | peaknet_only | classic_only | disagree | none   → force an identify outcome
 *   offline | error                                         → make every call fail
 *   no_eval                                                 → GET /v1/eval answers 404 eval_unavailable
 *   no_audio                                                → every track has audio_url: null
 */
import { PAPER_SPEEDS } from "../../speeds";
import { readWavInfo, decodeWavPcm16 } from "../../audio/wav";
import { rmsDb } from "../../audio/resample";
import { ApiError } from "../errors";
import type {
  EvalResponse,
  HealthResponse,
  HistoryItem,
  HistoryResponse,
  IdentifyParams,
  IdentifyResponse,
  StatsResponse,
  Track,
  TracksQuery,
  TracksResponse,
} from "../types";
import { mockIdentify, type MockScenario } from "./identify";
import {
  classicHitRate,
  classicTop1Rate,
  clamp01,
  MIN_SPEED_ESTIMATE_S,
  peaknetHitRate,
  peaknetSpeedMae,
} from "./model";
import { hashString, mulberry32, round } from "./rng";
import { MOCK_TRACK_COUNT, mockTrackById, mockTracks } from "./tracks";

const HISTORY_KEY = "anyspeed.mock.server-history";
const LENGTHS = [2, 3, 5, 6, 10];
const SEGMENTS_PER_TRACK = 59; // 30 s, 1 s segments, 0.5 s hop
const HASHES_PER_TRACK = 7500;

type StoredRun = HistoryItem & { client_id: string | null };

function scenario(): string {
  if (typeof window === "undefined") return "auto";
  return new URLSearchParams(window.location.search).get("mock_scenario") ?? "auto";
}

function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        reject(new DOMException("Aborted", "AbortError"));
      },
      { once: true },
    );
  });
}

/** Simulated network latency, plus the forced failure modes. */
async function gate(ms: number, signal?: AbortSignal) {
  await delay(ms, signal);
  const s = scenario();
  if (s === "offline") {
    throw new ApiError("unreachable", "Could not reach the recognition API.", 0);
  }
  if (s === "error") {
    throw new ApiError("internal", "Mock: the API reported an internal error.", 500);
  }
}

function readRuns(): StoredRun[] {
  try {
    const raw = window.sessionStorage.getItem(HISTORY_KEY);
    return raw ? (JSON.parse(raw) as StoredRun[]) : [];
  } catch {
    return [];
  }
}

function writeRuns(runs: StoredRun[]) {
  try {
    window.sessionStorage.setItem(HISTORY_KEY, JSON.stringify(runs.slice(0, 200)));
  } catch {
    /* storage full or blocked — the mock just forgets */
  }
}

function summarise(res: IdentifyResponse): HistoryItem {
  const one = (e: IdentifyResponse["engines"]["classic" | "peaknet"]) => ({
    matched: e.matched,
    track_id: e.matched ? (e.track?.id ?? null) : null,
    title: e.matched ? (e.track?.title ?? null) : null,
    artist: e.matched ? (e.track?.artist ?? null) : null,
    score: e.score,
    speed: e.speed,
    pitch_st: e.pitch_st,
    latency_ms: e.latency_ms,
  });
  return {
    id: res.id,
    created_at: res.created_at,
    source: res.clip.source,
    duration_s: res.clip.duration_s,
    truth: res.truth,
    classic: one(res.engines.classic),
    peaknet: one(res.engines.peaknet),
  };
}

/** A few runs "from other browsers" so the shared history is never empty in mock mode. */
function seededRuns(): StoredRun[] {
  const tracks = mockTracks();
  const now = Date.now();
  return [1.35, 1, 0.7].map((speed, i) => {
    const t = tracks[(i * 17 + 5) % tracks.length];
    const classicOk = speed === 1;
    return {
      id: `run_seed${i}`,
      created_at: new Date(now - (i + 1) * 3_600_000).toISOString(),
      source: "speedlab" as const,
      duration_s: 10,
      truth: { track_id: t.id, speed, pitch_st: 0 },
      classic: {
        matched: classicOk,
        track_id: classicOk ? t.id : null,
        title: classicOk ? t.title : null,
        artist: classicOk ? t.artist : null,
        score: classicOk ? 131 : 3,
        speed: null,
        pitch_st: null,
        latency_ms: 11 + i,
      },
      peaknet: {
        matched: true,
        track_id: t.id,
        title: t.title,
        artist: t.artist,
        score: 0.84 - i * 0.02,
        speed: round(speed * 1.006, 3),
        pitch_st: 0,
        latency_ms: 88 + i * 7,
      },
      client_id: "mock-other-browser",
    };
  });
}

function buildEval(): EvalResponse {
  const rand = mulberry32(hashString("eval"));
  const noise = () => (rand() - 0.5) * 0.012;
  const grid = (fn: (speed: number, length: number) => number | null, digits: number) =>
    LENGTHS.map((len) =>
      PAPER_SPEEDS.map((s) => {
        const v = fn(s, len);
        return v === null ? null : round(v, digits);
      }),
    );
  const rate = (fn: (speed: number, length: number) => number) =>
    grid((s, l) => {
      const v = fn(s, l);
      // Keep exact 0 / 1 plateaus crisp, jitter everything in between.
      return v > 0.995 || v < 0.005 ? clamp01(Math.round(v)) : clamp01(v + noise());
    }, 3);
  const speedOnly = (fn: (speed: number, length: number) => number) =>
    grid((s, l) => (l < MIN_SPEED_ESTIMATE_S ? null : fn(s, l)), 4);
  const queries = grid(() => 2000, 0);

  return {
    generated_at: "2026-01-01T00:00:00Z",
    dataset: {
      name: "MOCK — stand-in for the PeakNetFP time-stretched test set",
      tracks: MOCK_TRACK_COUNT,
      queries_per_cell: 2000,
      stretch_tool: "SoX tempo",
      stretched_audio: "Mock mode: no audio was stretched; these curves are generated in the browser.",
      database: `${MOCK_TRACK_COUNT} mock library tracks (no distractor tracks)`,
    },
    speeds: [...PAPER_SPEEDS],
    lengths_s: LENGTHS,
    engines: {
      classic: {
        hit_rate: rate(classicTop1Rate),
        found_rate: rate(classicHitRate),
        false_accept_rate: rate(() => 0.004),
        threshold: 10,
        queries,
      },
      peaknet: {
        hit_rate: rate(peaknetHitRate),
        found_rate: rate((s, l) => peaknetHitRate(s, l) - 0.012),
        false_accept_rate: rate((s, l) => 0.002 + 0.01 / l),
        threshold: 0.6,
        queries,
        speed_mae: speedOnly((s, l) => peaknetSpeedMae(s, l) * (0.9 + rand() * 0.2)),
        speed_within_5pct: speedOnly((s, l) => clamp01(0.995 - peaknetSpeedMae(s, l) * 2.5)),
      },
    },
    thresholds: { classic: 10, peaknet: 0.6 },
    paper: {
      reference:
        "Cortès-Sebastià et al., “PeakNetFP: Peak-based Neural Audio Fingerprinting Robust to Extreme Time Stretching”, ISMIR 2025 (arXiv:2506.21086)",
      note: "Mock mode: placeholder wording. In production this panel is filled by the API from the paper's text.",
      claims: [
        {
          text: "Top-1 hit rate above 90% for time-stretch factors from 0.5× to 2×.",
          source: "abstract",
        },
        {
          text: "Evaluated on 15 time-stretch factors and query lengths of 2, 3, 5, 6 and 10 s, stretched with SoX tempo.",
          source: "Sec. 4",
        },
      ],
    },
  };
}

let evalCache: EvalResponse | null = null;

export const mockApi = {
  async health(): Promise<HealthResponse> {
    await gate(120);
    return {
      status: "ok",
      version: "1.0.0-mock",
      engines: {
        classic: { ready: true, tracks: MOCK_TRACK_COUNT, hashes: MOCK_TRACK_COUNT * HASHES_PER_TRACK },
        peaknet: {
          ready: true,
          tracks: MOCK_TRACK_COUNT,
          segments: MOCK_TRACK_COUNT * SEGMENTS_PER_TRACK,
          index: "IVFPQ",
          params: 169000,
        },
      },
    };
  },

  async tracks(query: TracksQuery): Promise<TracksResponse> {
    await gate(180);
    const all = mockTracks();
    const q = query.q?.trim().toLowerCase();
    const filtered = all.filter(
      (t) =>
        (!q || t.title.toLowerCase().includes(q) || t.artist.toLowerCase().includes(q)) &&
        (!query.genre || t.genre === query.genre),
    );
    const limit = Math.min(500, Math.max(1, query.limit ?? 50));
    const offset = Math.max(0, query.offset ?? 0);
    const genres = Array.from(new Set(all.map((t) => t.genre).filter((g): g is string => !!g))).sort();
    const items = filtered.slice(offset, offset + limit);
    return {
      total: filtered.length,
      genres,
      items: scenario() === "no_audio" ? items.map((t) => ({ ...t, audio_url: null })) : items,
    };
  },

  async track(id: string): Promise<Track> {
    await gate(100);
    const t = mockTrackById(id);
    if (!t) throw new ApiError("not_found", `No track with id ${id}.`, 404);
    return scenario() === "no_audio" ? { ...t, audio_url: null } : t;
  },

  async identify(wav: Blob, params: IdentifyParams): Promise<IdentifyResponse> {
    if (wav.size > 4 * 1024 * 1024) {
      throw new ApiError("clip_too_large", "The clip is larger than 4 MB.", 413);
    }
    const buffer = await wav.arrayBuffer();
    const info = readWavInfo(buffer);
    if (!info) throw new ApiError("bad_audio", "The body is not a WAV file.", 422);
    if (info.durationS < 1) {
      throw new ApiError("clip_too_short", "The clip is shorter than 1 second.", 422);
    }
    await gate(350 + Math.random() * 300, params.signal);

    const decoded = decodeWavPcm16(buffer);
    const samples = decoded?.samples ?? new Float32Array(0);
    // Seed from the audio itself so the same clip always gives the same answer.
    let seed = info.frames;
    const step = Math.max(1, Math.floor(samples.length / 997));
    for (let i = 0; i < samples.length; i += step) {
      seed = (Math.imul(seed, 31) + Math.round(samples[i] * 32767)) >>> 0;
    }
    const truth =
      params.trueTrackId && params.trueSpeed
        ? { track_id: params.trueTrackId, speed: params.trueSpeed, pitch_st: params.truePitchSt ?? 0 }
        : null;
    const forced = scenario();
    const res = mockIdentify({
      durationS: Math.min(30, info.durationS),
      sampleRate: info.sampleRate,
      rmsDb: rmsDb(samples),
      seed: truth ? hashString(`${truth.track_id}:${truth.speed}:${truth.pitch_st}:${seed}`) : seed,
      source: params.source,
      truth,
      scenario: (["both", "peaknet_only", "classic_only", "disagree", "none"].includes(forced)
        ? forced
        : "auto") as MockScenario,
      debug: params.debug !== false,
    });
    writeRuns([{ ...summarise(res), client_id: params.clientId ?? null }, ...readRuns()]);
    return res;
  },

  async history(opts: { clientId?: string; limit?: number }): Promise<HistoryResponse> {
    await gate(160);
    const limit = Math.min(200, Math.max(1, opts.limit ?? 50));
    const all = [...readRuns(), ...seededRuns()];
    const items = all
      .filter((r) => !opts.clientId || r.client_id === opts.clientId)
      .slice(0, limit)
      .map((r) => {
        const item: HistoryItem & { client_id?: string | null } = { ...r };
        delete item.client_id;
        return item as HistoryItem;
      });
    return { persistent: true, items };
  },

  async evaluation(): Promise<EvalResponse> {
    await gate(220);
    if (scenario() === "no_eval") {
      throw new ApiError("eval_unavailable", "The evaluation has not been generated yet.", 404);
    }
    if (!evalCache) evalCache = buildEval();
    return evalCache;
  },

  async stats(): Promise<StatsResponse> {
    await gate(140);
    return {
      tracks: MOCK_TRACK_COUNT,
      hours_indexed: round((MOCK_TRACK_COUNT * 30) / 3600, 1),
      segments: MOCK_TRACK_COUNT * SEGMENTS_PER_TRACK,
      hashes: MOCK_TRACK_COUNT * HASHES_PER_TRACK,
      model_params: 169000,
      embedding_dim: 128,
      runs_total: readRuns().length + seededRuns().length,
    };
  },
};
