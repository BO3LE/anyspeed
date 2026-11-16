/** Anonymous per-browser id, generated once and kept in localStorage. */
import { useSyncExternalStore } from "react";

const KEY = "anyspeed.client_id";
const listeners = new Set<() => void>();

function randomId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  const bytes = new Uint8Array(16);
  if (typeof crypto !== "undefined" && crypto.getRandomValues) crypto.getRandomValues(bytes);
  else for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

let memoryId: string | null = null;

/** Returns the stored id, creating it on first use. Falls back to a per-tab id if storage is blocked. */
export function getClientId(): string {
  if (memoryId) return memoryId;
  try {
    const existing = window.localStorage.getItem(KEY);
    if (existing) {
      memoryId = existing;
      return existing;
    }
    memoryId = randomId();
    window.localStorage.setItem(KEY, memoryId);
  } catch {
    if (!memoryId) memoryId = randomId();
  }
  return memoryId;
}

/** Replace the id with a new one (used by "Clear my history"). */
export function resetClientId(): string {
  memoryId = randomId();
  try {
    window.localStorage.setItem(KEY, memoryId);
  } catch {
    /* storage blocked */
  }
  listeners.forEach((l) => l());
  return memoryId;
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** The id for use in rendering; null on the server and during hydration. */
export function useClientId(): string | null {
  return useSyncExternalStore(subscribe, getClientId, () => null);
}
