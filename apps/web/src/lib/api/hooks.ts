"use client";

import useSWR, { type SWRConfiguration } from "swr";
import { getEval, getHistory, getStats, getTrack, getTracks } from "./client";
import type { ApiError } from "./errors";
import type {
  EvalResponse,
  HistoryResponse,
  StatsResponse,
  Track,
  TracksQuery,
  TracksResponse,
} from "./types";

const base: SWRConfiguration = {
  revalidateOnFocus: false,
  // One quiet retry, then show the honest error state with a Retry button.
  errorRetryCount: 1,
  errorRetryInterval: 1500,
};

export function useStats() {
  return useSWR<StatsResponse, ApiError>("stats", getStats, base);
}

export function useEval() {
  return useSWR<EvalResponse, ApiError>("eval", getEval, base);
}

export function useTracks(query: TracksQuery, enabled = true) {
  return useSWR<TracksResponse, ApiError>(
    enabled ? ["tracks", query.q ?? "", query.genre ?? "", query.limit ?? 50, query.offset ?? 0] : null,
    () => getTracks(query),
    { ...base, keepPreviousData: true },
  );
}

export function useTrack(id: string | null) {
  return useSWR<Track, ApiError>(id ? ["track", id] : null, () => getTrack(id as string), base);
}

export function useServerHistory(clientId: string | null | undefined, enabled = true) {
  return useSWR<HistoryResponse, ApiError>(
    enabled ? ["history", clientId ?? "all"] : null,
    () => getHistory({ clientId: clientId ?? undefined, limit: 200 }),
    base,
  );
}
