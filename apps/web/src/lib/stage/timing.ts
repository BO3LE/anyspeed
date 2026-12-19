/**
 * Measuring the mouth against the sound, on the same functions the Stage draws with.
 *
 * Three questions, each answered from what was really sung (the synthesiser's own record of a sample):
 *   - when a silence begins, how long until the mouth is shut?
 *   - when a sustained vowel begins, how long until the mouth is open?
 *   - during silences, is the mouth ever open?
 */
import type { VisemeTrack } from "./contract";
import { BLEND_S, MOUTH_LEAD_S, mouthAt, opennessOf } from "./visemes";

/** What was really sung, from the synthesiser that made a sample (packages/visemes/samples/truth). */
export interface TruthSegment {
  start_s: number;
  end_s: number;
  phoneme: string;
  viseme: string;
}

export interface TimingEvent {
  kind: "close" | "open";
  /** When the sound changed: the start of the silence or of the vowel. */
  at_s: number;
  /** When the mouth got there, minus `at_s`. Negative means the mouth was early. */
  delay_s: number;
  /**
   * How far out of place an early mouth was. For `close`: how long it was shut while the voice still sounded.
   * For `open`: how long it was open before any sound (opening during the consonant that leads into the
   * vowel is not early: the voice has started).
   */
  early_s: number;
  /** Within the tolerance: not later than it, and not out of place for longer than it. */
  ok: boolean;
  /** For `open`: the mouth was already open from the sound before (a vowel sung on from another), so nothing had to open. */
  held?: boolean;
}

export interface TimingOptions {
  /** A silence or vowel must last this long to be measured. */
  minSilence?: number;
  minVowel?: number;
  /** The jaw opening under which the mouth counts as shut. */
  shut?: number;
  tolerance?: number;
  blend?: number;
  lead?: number;
}

const VOWELS = new Set(["aa", "E", "I", "O", "U"]);
/** A rest. A breathed "h" has no mouth shape of its own in the truth files, but it is sound, not silence. */
const isRest = (segment: TruthSegment) => segment.phoneme === "-";
const STEP_S = 0.001;
const SEARCH_S = 0.3;

/**
 * Shut means a jaw opening under `shut`; open means half of the opening the mouth has in the middle of the
 * vowel. The mouth is the one the Stage draws: `mouthAt` evaluated `lead` ahead of the audio clock.
 * A vowel whose mouth never opens, or a silence whose mouth never shuts, is reported with an infinite delay.
 */
export function measureTiming(track: VisemeTrack, truth: readonly TruthSegment[], options: TimingOptions = {}): TimingEvent[] {
  const { minSilence = 0.15, minVowel = 0.2, shut = 0.05, tolerance = 0.08, blend = BLEND_S, lead = MOUTH_LEAD_S } = options;
  const buffer = new Float32Array(15);
  const open = (t: number) => opennessOf(mouthAt(track, t + lead, buffer, blend));
  /** Walk back from `from` to the last moment `test` held, then forward to the first moment it no longer does. */
  const crossing = (from: number, test: (value: number) => boolean): number | null => {
    let start: number | null = null;
    for (let t = from; t >= from - SEARCH_S; t -= STEP_S) {
      if (test(open(t))) {
        start = t;
        break;
      }
    }
    if (start === null) return Number.NEGATIVE_INFINITY; // it never held: the mouth was there all along
    for (let t = start; t <= from + SEARCH_S; t += STEP_S) if (!test(open(t))) return t;
    return null;
  };

  const events: TimingEvent[] = [];
  let soundFrom = 0;
  truth.forEach((segment, i) => {
    const length = segment.end_s - segment.start_s;
    const before = i > 0 ? truth[i - 1] : null;
    if (!isRest(segment) && (!before || isRest(before))) soundFrom = segment.start_s;

    if (isRest(segment) && before && !isRest(before) && length >= minSilence) {
      const found = crossing(segment.start_s, (value) => value >= shut);
      const delay = found === null ? Number.POSITIVE_INFINITY : Math.max(found, segment.start_s - SEARCH_S) - segment.start_s;
      const early = Math.max(0, -delay);
      events.push({ kind: "close", at_s: segment.start_s, delay_s: delay, early_s: early, ok: delay <= tolerance && early <= tolerance });
    }
    if (VOWELS.has(segment.viseme) && length >= minVowel) {
      const target = open(segment.start_s + length / 2);
      if (target <= shut) {
        events.push({ kind: "open", at_s: segment.start_s, delay_s: Number.POSITIVE_INFINITY, early_s: 0, ok: false });
        return;
      }
      const found = crossing(segment.start_s, (value) => value < target / 2);
      const moment = found === null ? Number.POSITIVE_INFINITY : Math.max(found, segment.start_s - SEARCH_S);
      const delay = moment - segment.start_s;
      const early = Math.max(0, soundFrom - moment);
      const ok = delay <= tolerance && early <= tolerance;
      events.push({ kind: "open", at_s: segment.start_s, delay_s: delay, early_s: early, ok, ...(found === Number.NEGATIVE_INFINITY && ok ? { held: true } : {}) });
    }
  });
  return events;
}

/**
 * The share of silent time (0..1) during which the mouth is open, over silences of at least `minSilence`,
 * leaving out `guard` seconds at each end where the mouth is rightly still moving.
 */
export function openDuringSilence(track: VisemeTrack, truth: readonly TruthSegment[], options: TimingOptions & { guard?: number } = {}): number {
  const { minSilence = 0.25, shut = 0.05, guard = 0.08, blend = BLEND_S, lead = MOUTH_LEAD_S } = options;
  const buffer = new Float32Array(15);
  let total = 0;
  let open = 0;
  for (const segment of truth) {
    if (!isRest(segment) || segment.end_s - segment.start_s < minSilence) continue;
    for (let t = segment.start_s + guard; t <= segment.end_s - guard; t += STEP_S) {
      total += 1;
      if (opennessOf(mouthAt(track, t + lead, buffer, blend)) >= shut) open += 1;
    }
  }
  return total === 0 ? 0 : open / total;
}

export interface TimingSummary {
  /** Events timed. Vowels whose mouth was already open (`held`) are counted apart, not here. */
  count: number;
  held: number;
  /** How many were within the tolerance. */
  ok: number;
  /** Median delay; negative is early. */
  median_ms: number;
  /** The latest the mouth was. */
  latest_ms: number;
  /** The earliest the mouth was, as a delay (so zero or negative). */
  earliest_ms: number;
  /** The longest the mouth was out of place by being early (see TimingEvent.early_s). */
  worst_early_ms: number;
}

export function summarise(events: readonly TimingEvent[], kind: TimingEvent["kind"]): TimingSummary {
  const ofKind = events.filter((e) => e.kind === kind);
  const chosen = ofKind.filter((e) => !e.held);
  const delays = chosen.map((e) => e.delay_s * 1000).sort((a, b) => a - b);
  const round = (x: number) => (Number.isFinite(x) ? Math.round(x * 10) / 10 : x);
  return {
    count: chosen.length,
    held: ofKind.length - chosen.length,
    ok: chosen.filter((e) => e.ok).length,
    median_ms: delays.length ? round(delays[Math.floor(delays.length / 2)]) : 0,
    latest_ms: delays.length ? round(Math.max(0, delays[delays.length - 1])) : 0,
    earliest_ms: delays.length ? round(Math.min(0, delays[0])) : 0,
    worst_early_ms: round(chosen.reduce((worst, e) => Math.max(worst, e.early_s * 1000), 0)),
  };
}
