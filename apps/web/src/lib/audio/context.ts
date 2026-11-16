/** Cross-browser access to the Web Audio constructors (older Safari uses webkit prefixes). */

type WebkitWindow = Window & {
  webkitAudioContext?: typeof AudioContext;
  webkitOfflineAudioContext?: typeof OfflineAudioContext;
};

export function audioContextCtor(): typeof AudioContext | null {
  if (typeof window === "undefined") return null;
  return window.AudioContext ?? (window as WebkitWindow).webkitAudioContext ?? null;
}

export function offlineContextCtor(): typeof OfflineAudioContext | null {
  if (typeof window === "undefined") return null;
  return window.OfflineAudioContext ?? (window as WebkitWindow).webkitOfflineAudioContext ?? null;
}

/** Create an OfflineAudioContext, or null if the browser refuses this sample rate. */
export function tryOfflineContext(
  channels: number,
  length: number,
  sampleRate: number,
): OfflineAudioContext | null {
  const Ctor = offlineContextCtor();
  if (!Ctor) return null;
  try {
    return new Ctor(channels, Math.max(1, length), sampleRate);
  } catch {
    return null;
  }
}
