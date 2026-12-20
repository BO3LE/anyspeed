/**
 * One sound at a time.
 *
 * The Stage has the performance's own player, the original excerpt it is compared with, and the song
 * preview in the Studio panel. Each joins this group; whenever one starts, the others are paused. The
 * performance's <audio> element is only ever paused from here, never given a file or started, so the
 * rules in playback.ts stay as they are.
 */

/** The part of an <audio> element the group needs. */
export interface SoloMember {
  paused: boolean;
  pause(): void;
  addEventListener(type: "play", listener: () => void): void;
  removeEventListener(type: "play", listener: () => void): void;
}

export interface SoloGroup {
  /** Add an element. Returns the function that takes it out again. Joining twice is the same as joining once. */
  join(member: SoloMember): () => void;
  /** Pause every member but this one. Call it inside the tap that starts `member`, before play(). */
  quietOthers(member: SoloMember | null): void;
}

export function createSoloGroup(): SoloGroup {
  const members = new Map<SoloMember, () => void>();
  const quietOthers = (member: SoloMember | null) => {
    for (const other of members.keys()) if (other !== member && !other.paused) other.pause();
  };
  return {
    quietOthers,
    join(member) {
      if (!members.has(member)) {
        // Also catches a start the page did not make itself: the browser's own play button, a media key.
        const onPlay = () => quietOthers(member);
        member.addEventListener("play", onPlay);
        members.set(member, onPlay);
      }
      return () => {
        const onPlay = members.get(member);
        if (!onPlay) return;
        member.removeEventListener("play", onPlay);
        members.delete(member);
      };
    },
  };
}

/** Everything that makes sound on the Stage page. */
export const STAGE_SOUND = createSoloGroup();
