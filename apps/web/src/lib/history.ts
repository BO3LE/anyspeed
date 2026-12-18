/**
 * This browser's own search history, kept in localStorage.
 * Stores the compact per-run summary (same shape as GET /v1/history items),
 * never audio.
 */
import { useSyncExternalStore } from "react";
import type { EngineResult, HistoryItem, IdentifyResponse } from "./api/types";
import { resetClientId } from "./clientId";

const KEY = "anyspeed.history.v1";
const MAX_ITEMS = 200;
const EMPTY: HistoryItem[] = [];

const listeners = new Set<() => void>();
let snapshot: HistoryItem[] | null = null;

function read(): HistoryItem[] {
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return EMPTY;
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as HistoryItem[]) : EMPTY;
  } catch {
    return EMPTY;
  }
}

function write(items: HistoryItem[]) {
  snapshot = items;
  try {
    window.localStorage.setItem(KEY, JSON.stringify(items));
  } catch {
    /* storage full or blocked: keep the in-memory copy for this tab */
  }
  listeners.forEach((l) => l());
}

function summariseEngine(e: EngineResult) {
  return {
    matched: e.matched,
    track_id: e.matched ? (e.track?.id ?? null) : null,
    title: e.matched ? (e.track?.title ?? null) : null,
    artist: e.matched ? (e.track?.artist ?? null) : null,
    score: e.score,
    speed: e.speed,
    pitch_st: e.pitch_st,
    latency_ms: e.latency_ms,
  };
}

export function summariseRun(res: IdentifyResponse): HistoryItem {
  return {
    id: res.id,
    created_at: res.created_at,
    source: res.clip.source,
    duration_s: res.clip.duration_s,
    truth: res.truth,
    classic: summariseEngine(res.engines.classic),
    peaknet: summariseEngine(res.engines.peaknet),
  };
}

export function getLocalHistory(): HistoryItem[] {
  if (typeof window === "undefined") return EMPTY;
  if (!snapshot) snapshot = read();
  return snapshot;
}

export function addToLocalHistory(res: IdentifyResponse) {
  const item = summariseRun(res);
  const rest = getLocalHistory().filter((r) => r.id !== item.id);
  write([item, ...rest].slice(0, MAX_ITEMS));
}

/** Forget this browser's runs and start over with a fresh anonymous id. */
export function clearLocalHistory() {
  write([]);
  resetClientId();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = (e: StorageEvent) => {
    if (e.key === KEY) {
      snapshot = read();
      listener();
    }
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

export function useLocalHistory(): HistoryItem[] {
  return useSyncExternalStore(subscribe, getLocalHistory, () => EMPTY);
}

/** Merge local and server runs, newest first, without duplicates. */
export function mergeHistory(local: HistoryItem[], server: HistoryItem[]): HistoryItem[] {
  const byId = new Map<string, HistoryItem>();
  for (const item of server) byId.set(item.id, item);
  for (const item of local) if (!byId.has(item.id)) byId.set(item.id, item);
  return Array.from(byId.values()).sort((a, b) => b.created_at.localeCompare(a.created_at));
}
