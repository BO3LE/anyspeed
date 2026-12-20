/**
 * What the Stage says about where a performance's voice came from.
 *
 * The rule (docs/STUDIO_CONTRACT.md): the origin is always shown, and a `local` or `mock` performance is
 * never presented as a real voice conversion.
 */
import { ELEVENLABS_ATTRIBUTION, type Origin, type Performance } from "./contract";

export interface OriginNote {
  origin: Origin;
  /** The word on the badge. */
  label: string;
  /** One sentence for the reader. */
  text: string;
  /** True for a voice converted by ElevenLabs; false for everything that must not be mistaken for one. */
  converted: boolean;
  /** The credit line to show next to the performance, or null. */
  attribution: string | null;
}

const NOTES: Record<Origin, Pick<OriginNote, "label" | "text" | "converted">> = {
  live: { label: "LIVE", text: "Voice converted just now.", converted: true },
  cached: { label: "CACHED", text: "Voice converted earlier and played back from the cache.", converted: true },
  local: { label: "LOCAL", text: "Made by the Studio's own local voice processing, without the voice service. This is not a voice conversion.", converted: false },
  mock: { label: "MOCK", text: "Development sample from a synthesiser. This is not a voice conversion.", converted: false },
};

export function describeOrigin(performance: Pick<Performance, "origin" | "provider" | "attribution">): OriginNote {
  const note = NOTES[performance.origin];
  // ElevenLabs asks for the credit on everything it converted, whether or not the manifest remembered it.
  const attribution = performance.provider === "elevenlabs" ? ELEVENLABS_ATTRIBUTION : performance.attribution;
  return { origin: performance.origin, ...note, attribution: attribution ?? null };
}

/**
 * What a performance could not do as asked (a fall-back, a skipped step), ready to show: trimmed, without
 * blanks or repeats. Empty when there is nothing to say, and then nothing is shown.
 */
export function warningsOf(performance: Pick<Performance, "warnings">): string[] {
  const list = Array.isArray(performance.warnings) ? performance.warnings : [];
  const cleaned = list.filter((w): w is string => typeof w === "string").map((w) => w.trim()).filter((w) => w !== "");
  return [...new Set(cleaned)];
}

/** A licence link is shown only when it is an ordinary web address. */
export function safeLink(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : null;
  } catch {
    return null;
  }
}
