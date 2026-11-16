/** Plain-language reading of an identify response. */
import type { EngineResult, IdentifyResponse } from "./api/types";
import { describeSpeed, formatSpeed, ORIGINAL_SPEED_TOLERANCE } from "./speeds";

export type Outcome = "correct" | "wrong" | "not_found";

/** How an engine did against a known answer (Speed Lab). */
export function outcomeFor(engine: EngineResult, truth: { track_id: string } | null): Outcome | null {
  if (!truth) return null;
  if (!engine.matched) return "not_found";
  return engine.track?.id === truth.track_id ? "correct" : "wrong";
}

export const OUTCOME_LABEL: Record<Outcome, string> = {
  correct: "Correct",
  wrong: "Wrong song",
  not_found: "Not found",
};

export type VerdictTone = "good" | "mixed" | "bad";

export interface Verdict {
  tone: VerdictTone;
  text: string;
}

function missText(o: Outcome | null): string {
  return o === "wrong" ? "picked the wrong song" : "found nothing";
}

export function verdictFor(res: IdentifyResponse): Verdict {
  const { classic, peaknet } = res.engines;
  const speed = peaknet.speed;

  if (res.truth) {
    const at = formatSpeed(res.truth.speed);
    const c = outcomeFor(classic, res.truth);
    const p = outcomeFor(peaknet, res.truth);
    if (c === "correct" && p === "correct") {
      return { tone: "good", text: `At ${at}, both engines named the right song.` };
    }
    if (p === "correct") {
      return { tone: "mixed", text: `At ${at}, PeakNetFP named the right song; Classic ${missText(c)}.` };
    }
    if (c === "correct") {
      return { tone: "mixed", text: `At ${at}, Classic named the right song; PeakNetFP ${missText(p)}.` };
    }
    return { tone: "bad", text: `At ${at}, neither engine named the right song.` };
  }

  switch (res.agreement) {
    case "both_same":
      if (speed !== null && Math.abs(speed - 1) > ORIGINAL_SPEED_TOLERANCE) {
        return {
          tone: "good",
          text: `Both engines found the same song, even though it is playing at ${formatSpeed(speed)}.`,
        };
      }
      return { tone: "good", text: "Both engines found the same song, playing at its original speed." };
    case "peaknet_only":
      if (speed !== null && Math.abs(speed - 1) > ORIGINAL_SPEED_TOLERANCE) {
        return {
          tone: "mixed",
          text: `Only PeakNetFP found it: the clip is playing at ${formatSpeed(speed)} (${describeSpeed(speed)}), which scrambles the time gaps Classic relies on.`,
        };
      }
      return { tone: "mixed", text: "Only PeakNetFP found a match; Classic stayed below its threshold." };
    case "classic_only":
      return { tone: "mixed", text: "Only Classic found a match; PeakNetFP's best guess stayed below its threshold." };
    case "disagree":
      return { tone: "bad", text: "The engines disagree: each one picked a different song, so treat this with caution." };
    default:
      return {
        tone: "bad",
        text: "Neither engine found a match. The song is probably not in our library, or the clip was too quiet or noisy.",
      };
  }
}
