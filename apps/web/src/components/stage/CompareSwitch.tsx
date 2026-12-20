"use client";

/**
 * Hear the persona's version and the excerpt it was made from, one after the other, from the same place.
 *
 * The original has its own <audio> element. The performance's element (PerformancePlayer) is not touched
 * here beyond being paused, moved and started inside a tap, which lib/stage/playback.ts allows.
 * Mount it with `key={performance.id}`: another performance gets a fresh element.
 */
import { useEffect, useRef, useState } from "react";
import { formatClock } from "@/lib/format";
import { claimPlaybackSession, startInTap } from "@/lib/stage/playback";
import { STAGE_SOUND } from "@/lib/stage/solo";

export function CompareSwitch({
  personaName,
  title,
  originalSrc,
  durationS,
  stageAudio,
  stagePlaying,
  onOriginalPlaying,
}: {
  personaName: string;
  title: string;
  /** The unchanged excerpt: same start and length as the performance. */
  originalSrc: string;
  durationS: number;
  /** The performance's own <audio> element. */
  stageAudio: () => HTMLAudioElement | null;
  stagePlaying: boolean;
  onOriginalPlaying: (playing: boolean) => void;
}) {
  const original = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [failed, setFailed] = useState(false);
  /** The side asked for last; what is sounding right now wins over it. */
  const [asked, setAsked] = useState<"version" | "original">("version");
  const side = playing ? "original" : stagePlaying ? "version" : asked;

  useEffect(() => {
    const element = original.current;
    if (!element) return;
    const leave = STAGE_SOUND.join(element);
    return () => {
      leave();
      element.pause();
    };
  }, []);

  const report = (now: boolean) => {
    setPlaying(now);
    onOriginalPlaying(now);
  };

  /** The same place in the other recording, unless that is at its very end. */
  const carriedOver = (seconds: number) => (Number.isFinite(seconds) && seconds > 0 && seconds < durationS - 0.5 ? seconds : 0);

  const hearOriginal = () => {
    const element = original.current;
    if (!element || failed) return;
    if (playing) {
      element.pause();
      return;
    }
    const at = carriedOver(stagePlaying ? (stageAudio()?.currentTime ?? 0) : element.currentTime);
    // Everything up to play() happens inside this click, which is what Safari and iPhones need.
    STAGE_SOUND.quietOthers(element);
    claimPlaybackSession();
    const seek = () => {
      try {
        element.currentTime = at;
      } catch {
        // A browser that will not take a position yet gets it once the file's length is known.
      }
    };
    seek();
    if (element.readyState < 1) element.addEventListener("loadedmetadata", seek, { once: true });
    setAsked("original");
    element.play().catch(() => report(false));
  };

  const hearVersion = () => {
    const stage = stageAudio();
    if (!stage) return;
    const element = original.current;
    setAsked("version");
    if (element && !element.paused) {
      const at = carriedOver(element.currentTime);
      element.pause();
      try {
        stage.currentTime = at;
      } catch {
        // It then carries on from where it was.
      }
    }
    if (stage.paused) void startInTap(stage);
  };

  const button = (current: boolean) => `rounded-xl border border-ink px-3 py-1.5 text-sm transition-colors ${current ? "bg-ink text-paper" : "bg-paper hover:bg-mist"}`;

  return (
    <div role="group" aria-label="Compare with the original" data-testid="compare-switch" data-side={side} className="flex flex-col gap-2">
      <p className="eyebrow text-ink-soft">Compare</p>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" aria-pressed={side === "version"} onClick={hearVersion} className={button(side === "version")} data-testid="compare-version">
          {personaName}&rsquo;s version
        </button>
        <button type="button" aria-pressed={side === "original"} onClick={hearOriginal} disabled={failed} className={`${button(side === "original")} disabled:opacity-50`} data-testid="compare-original">
          Original excerpt
        </button>
        {(playing || (side === "original" && time > 0)) && (
          <span className="num text-sm text-ink-soft" role="status">
            {playing ? "playing the original" : "original paused"} · {formatClock(time)} / {formatClock(durationS)}
          </span>
        )}
      </div>
      <audio
        ref={original}
        preload="none"
        src={originalSrc}
        aria-label={`The original excerpt of ${title}`}
        onPlay={() => report(true)}
        onPause={() => report(false)}
        onEnded={() => report(false)}
        onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
        onError={() => {
          setFailed(true);
          report(false);
        }}
      />
      <p className="text-sm text-ink-soft">
        {failed
          ? "The original excerpt could not be loaded."
          : `The original is the same part of the song, unchanged. ${personaName} only sings ${personaName}’s version: the character rests while the original plays.`}
      </p>
    </div>
  );
}
