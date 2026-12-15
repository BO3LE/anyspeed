/**
 * One shared wawa-lipsync analyser for the page.
 *
 * `Lipsync.connectAudio()` wires the <audio> element into its own AudioContext
 * (element → analyser → destination). That is the ONLY route the sound takes
 * once connected, so nothing is double-routed. An element can be bound to a
 * context only once, which is why this is a singleton and why we remember the
 * elements we have already bound.
 */
import { Lipsync } from "wawa-lipsync";

let instance: Lipsync | null = null;
const bound = new WeakSet<HTMLMediaElement>();

export function getLipsync(): Lipsync {
  instance ??= new Lipsync();
  return instance;
}

/**
 * Attach the lip-sync analyser to a playing element. Call it from (or right
 * after) a play gesture: it also resumes the AudioContext. Returns false if the
 * element has no source yet (wawa-lipsync would silently give up for good).
 */
export function connectLipsync(el: HTMLMediaElement): boolean {
  if (!el.src) return false;
  getLipsync().connectAudio(el); // resumes the context; no-op re-bind for a known element
  bound.add(el);
  return true;
}

export function isLipsyncBound(el: HTMLMediaElement | null): boolean {
  return !!el && bound.has(el);
}
