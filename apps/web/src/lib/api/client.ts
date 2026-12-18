/**
 * API client. The browser only ever calls its own origin at /engine/*,
 * which Next.js rewrites to the recognition API (see next.config.ts).
 *
 * Mock mode: when NEXT_PUBLIC_API_MOCK === "1" (inlined at build time) every
 * call is answered by the in-browser mock in ./mock. The flag is the only way
 * in — there is no automatic fallback to mock data when the real API fails.
 */
import type {
  EvalResponse,
  HealthResponse,
  HistoryResponse,
  IdentifyParams,
  IdentifyResponse,
  StatsResponse,
  Track,
  TracksQuery,
  TracksResponse,
} from "./types";
import { ApiError, isAbortError } from "./errors";

export { ApiError, isAbortError };

export const API_BASE = "/engine";
export const IS_MOCK = process.env.NEXT_PUBLIC_API_MOCK === "1";

/**
 * The mock, or null. Written as a literal comparison against the build-time
 * env value so the bundler drops the import (and the whole mock) when the flag
 * is off.
 */
async function mock() {
  if (process.env.NEXT_PUBLIC_API_MOCK === "1") {
    return (await import("./mock")).mockApi;
  }
  return null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { Accept: "application/json", ...(init?.headers ?? {}) },
    });
  } catch (e) {
    if (isAbortError(e)) throw e;
    throw new ApiError(
      "unreachable",
      "Could not reach the recognition API.",
      0,
    );
  }

  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }

  if (!res.ok) {
    const err =
      body && typeof body === "object" && "error" in body
        ? (body as { error?: { code?: unknown; message?: unknown } }).error
        : null;
    if (err && typeof err.code === "string") {
      throw new ApiError(
        err.code,
        typeof err.message === "string" ? err.message : "Request failed.",
        res.status,
      );
    }
    // A non-JSON 5xx is what the Next.js rewrite returns when the API is down.
    if (res.status >= 500) {
      throw new ApiError(
        "unreachable",
        "Could not reach the recognition API.",
        res.status,
      );
    }
    throw new ApiError(
      "http_error",
      `The API answered with status ${res.status}.`,
      res.status,
    );
  }

  if (body === null) {
    throw new ApiError(
      "bad_response",
      "The API sent a response that is not JSON.",
      res.status,
    );
  }
  return body as T;
}

function qs(params: Record<string, string | number | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export async function getHealth(): Promise<HealthResponse> {
  const m = await mock();
  if (m) return m.health();
  return request<HealthResponse>("/health");
}

export async function getTracks(query: TracksQuery = {}): Promise<TracksResponse> {
  const m = await mock();
  if (m) return m.tracks(query);
  return request<TracksResponse>(
    `/v1/tracks${qs({
      q: query.q,
      genre: query.genre,
      limit: query.limit,
      offset: query.offset,
    })}`,
  );
}

export async function getTrack(id: string): Promise<Track> {
  const m = await mock();
  if (m) return m.track(id);
  return request<Track>(`/v1/tracks/${encodeURIComponent(id)}`);
}

export async function identify(
  wav: Blob,
  params: IdentifyParams,
): Promise<IdentifyResponse> {
  const m = await mock();
  if (m) return m.identify(wav, params);
  return request<IdentifyResponse>(
    `/v1/identify${qs({
      source: params.source,
      debug: params.debug === false ? 0 : 1,
      engines: params.engines?.join(","),
      true_track_id: params.trueTrackId,
      true_speed: params.trueSpeed,
      true_pitch_st: params.truePitchSt,
      client_id: params.clientId,
    })}`,
    {
      method: "POST",
      headers: { "Content-Type": "audio/wav" },
      body: wav,
      signal: params.signal,
    },
  );
}

export async function getHistory(
  opts: { clientId?: string; limit?: number } = {},
): Promise<HistoryResponse> {
  const m = await mock();
  if (m) return m.history(opts);
  return request<HistoryResponse>(
    `/v1/history${qs({ client_id: opts.clientId, limit: opts.limit })}`,
  );
}

export async function getEval(): Promise<EvalResponse> {
  const m = await mock();
  if (m) return m.evaluation();
  return request<EvalResponse>("/v1/eval");
}

export async function getStats(): Promise<StatsResponse> {
  const m = await mock();
  if (m) return m.stats();
  return request<StatsResponse>("/v1/stats");
}
