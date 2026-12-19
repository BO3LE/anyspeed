/**
 * One shared wawa-lipsync analyser for the page.
 *
 * `Lipsync.connectAudio()` wires the <audio> element into its own AudioContext
 * (element → analyser → destination). That is the ONLY route the sound takes
 * once connected, so nothing is double-routed. An element can be bound to a
 * context only once, which is why this is a singleton and why we remember the
 * elements we have already bound.
 *
 * Because the element's sound then depends on that context running, the context
 * must be created and resumed inside the user's own tap or click: Safari leaves
 * a context started any other way suspended, which would make the song silent.
 * So `connectLipsync` is the only thing that creates it, and it is called from
 * the play button's click handler (see BufferPlayer `onBeforePlay`).
 */
import { Lipsync } from "wawa-lipsync";

let instance: Lipsync | null = null;
const bound = new WeakSet<HTMLMediaElement>();

/** The analyser, if a play gesture has created it. Never creates one. */
export function peekLipsync(): Lipsync | null {
  return instance;
}

/**
 * Attach the lip-sync analyser to an element. Call it synchronously from the
 * click or tap that starts playback: it creates (first time) and resumes the
 * AudioContext. Returns false if the element has no source yet (wawa-lipsync
 * would silently give up for good).
 */
export function connectLipsync(el: HTMLMediaElement): boolean {
  if (!el.src) return false;
  instance ??= new Lipsync();
  instance.connectAudio(el); // resumes the context; no-op re-bind for a known element
  bound.add(el);
  return true;
}

export function isLipsyncBound(el: HTMLMediaElement | null): boolean {
  return !!el && bound.has(el);
}
