/**
 * Starting sound the way Safari and iPhones allow it.
 *
 * Two rules decide whether a phone plays anything:
 *  - play() must be called inside the tap (or key press) itself, on an element the page already has.
 *    The Stage therefore keeps ONE <audio> element for its whole life and gives it a new file inside
 *    the same handler that starts it, instead of mounting a new element with `autoplay`.
 *  - On iOS the page must say it plays media, or the ring/silent switch mutes it:
 *    `navigator.audioSession.type = "playback"`.
 */

/** The part of an <audio> element this file needs, so the logic can be tested without a browser. */
export interface AudioLike {
  getAttribute(name: string): string | null;
  src: string;
  currentTime: number;
  paused: boolean;
  play(): Promise<void>;
  pause(): void;
}

interface AudioSessionHolder {
  audioSession?: { type?: string };
}

/**
 * Tell iOS that this page plays media. True when the browser has an audio session and it is now
 * "playback"; false everywhere else, where nothing needs to be done.
 */
export function claimPlaybackSession(nav: unknown = typeof navigator === "undefined" ? undefined : navigator): boolean {
  const session = (nav as AudioSessionHolder | undefined)?.audioSession;
  if (!session) return false;
  try {
    if (session.type !== "playback") session.type = "playback";
    return session.type === "playback";
  } catch {
    return false;
  }
}

/**
 * Put a file on the element without starting it. Does nothing when the element already has that file:
 * setting `src` again, even to the same address, makes the browser start loading from scratch and stops
 * whatever was playing.
 */
export function showFile(element: AudioLike, src: string): boolean {
  if (element.getAttribute("src") === src) return false;
  element.src = src;
  return true;
}

export interface StartOptions {
  /** The file to play; omit to carry on with the one the element has. */
  src?: string;
  /** Where to start in a newly given file, in seconds: the same place in another version of one excerpt. */
  at?: number;
  nav?: unknown;
}

/**
 * Start playing. Everything up to and including play() happens before this function returns, so calling
 * it from a click or key handler keeps the start inside the visitor's gesture. Resolves to false when
 * the browser refused (no gesture, or the file could not be played); it never rejects.
 */
export function startInTap(element: AudioLike, options: StartOptions = {}): Promise<boolean> {
  claimPlaybackSession(options.nav);
  if (options.src !== undefined && showFile(element, options.src) && options.at !== undefined && options.at > 0) {
    try {
      // Before the new file's length is known this sets where playback will begin.
      element.currentTime = options.at;
    } catch {
      // A browser that will not take a position yet starts from the beginning.
    }
  }
  let started: Promise<void>;
  try {
    started = element.play();
  } catch {
    return Promise.resolve(false);
  }
  return Promise.resolve(started).then(
    () => true,
    () => false,
  );
}

/** Play when paused, pause when playing, from a tap or a key press. */
export function toggleInTap(element: AudioLike, nav?: unknown): Promise<boolean> {
  if (element.paused) return startInTap(element, { nav });
  element.pause();
  return Promise.resolve(false);
}
