/**
 * What the Stage says about where a performance's voice came from.
 *
 * The rule (docs/STUDIO_CONTRACT.md): the origin is always shown, and a `local` or `mock` performance is
 * never presented as a real voice conversion.
 */
import { ELEVENLABS_ATTRIBUTION, PROVENANCE_LABELS, type Origin, type Performance, type ProvenanceLabel } from "./contract";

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
  live: { label: "ElevenLabs (live)", text: "Voice converted just now.", converted: true },
  cached: { label: "ElevenLabs (cached)", text: "Voice converted earlier and played back from the cache.", converted: true },
  local: { label: "Local DSP", text: "Made by the Studio's own local voice processing, without the voice service. This is not a voice conversion.", converted: false },
  mock: { label: "MOCK (synthetic)", text: "Development sample from a synthesiser. This is not a voice conversion.", converted: false },
};

const ORIGIN_OF_LABEL: Record<ProvenanceLabel, Origin> = { "elevenlabs-live": "live", "elevenlabs-cached": "cached", "local-dsp": "local", mock: "mock" };

/**
 * The origin the Studio's `provenance.label` states, or null when the field is absent, unknown, or contradicts the
 * provider. A simulated result (a test server on the laptop) is always MOCK. An ElevenLabs label is accepted only
 * when the provider is ElevenLabs as well, so a label can never claim more than the rest of the manifest.
 */
function originFromProvenance(performance: Pick<Performance, "provider" | "provenance">): Origin | null {
  const p = performance.provenance;
  if (!p || typeof p !== "object") return null;
  if (p.simulated === true) return "mock";
  if (!(PROVENANCE_LABELS as readonly string[]).includes(p.label)) return null;
  const origin = ORIGIN_OF_LABEL[p.label];
  if ((origin === "live" || origin === "cached") && performance.provider !== "elevenlabs") return null;
  return origin;
}

export function describeOrigin(performance: Pick<Performance, "origin" | "provider" | "attribution"> & Partial<Pick<Performance, "provenance">>): OriginNote {
  const stated = originFromProvenance({ provider: performance.provider, provenance: performance.provenance });
  if (stated) {
    const attribution = NOTES[stated].converted ? ELEVENLABS_ATTRIBUTION : performance.attribution;
    return { origin: stated, ...NOTES[stated], attribution: attribution ?? null };
  }
  // No usable provenance: the audio source label comes from the origin the Studio recorded, checked against the provider: a
  // performance whose provider is not ElevenLabs is never labelled as ElevenLabs, whatever the origin says.
  // (Switch point: if the contract gains a dedicated provenance field, read it here.)
  const notElevenLabs = performance.provider !== "elevenlabs";
  const effective: Origin = (performance.origin === "live" || performance.origin === "cached") && notElevenLabs
    ? (performance.provider === "mock" ? "mock" : "local")
    : performance.origin;
  const note = NOTES[effective];
  // ElevenLabs asks for the credit on everything it converted, whether or not the manifest remembered it.
  const attribution = note.converted && performance.provider === "elevenlabs" ? ELEVENLABS_ATTRIBUTION : performance.attribution;
  return { origin: effective, ...note, attribution: attribution ?? null };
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
