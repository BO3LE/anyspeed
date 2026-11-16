"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export interface PreviewState {
  /** Track id that is loading or playing, if any. */
  activeId: string | null;
  status: "idle" | "loading" | "playing" | "error";
  /** 0..1 progress through the preview. */
  progress: number;
}

const IDLE: PreviewState = { activeId: null, status: "idle", progress: 0 };

/** One shared <audio> element for a list of previews, so only one plays at a time. */
export function usePreview() {
  const audio = useRef<HTMLAudioElement | null>(null);
  const [state, setState] = useState<PreviewState>(IDLE);

  const release = useCallback(() => {
    const el = audio.current;
    audio.current = null;
    if (!el) return;
    el.onplaying = el.ontimeupdate = el.onended = el.onerror = null;
    el.pause();
    el.removeAttribute("src");
    el.load();
  }, []);

  const stop = useCallback(() => {
    release();
    setState(IDLE);
  }, [release]);

  useEffect(() => release, [release]);

  const toggle = useCallback(
    (id: string, url: string) => {
      const wasActive = state.activeId === id && state.status !== "error";
      release();
      if (wasActive) {
        setState(IDLE);
        return;
      }
      // A fresh element per preview keeps the event wiring trivially correct.
      const el = new Audio();
      el.preload = "auto";
      el.onplaying = () => setState((s) => (s.activeId === id ? { ...s, status: "playing" } : s));
      el.ontimeupdate = () => {
        if (el.duration > 0) {
          const progress = el.currentTime / el.duration;
          setState((s) => (s.activeId === id ? { ...s, progress } : s));
        }
      };
      el.onended = () => setState((s) => (s.activeId === id ? IDLE : s));
      el.onerror = () => setState((s) => (s.activeId === id ? { activeId: id, status: "error", progress: 0 } : s));
      el.src = url;
      audio.current = el;
      setState({ activeId: id, status: "loading", progress: 0 });
      void el.play().catch(() => {
        setState((s) => (s.activeId === id ? { activeId: id, status: "error", progress: 0 } : s));
      });
    },
    [release, state.activeId, state.status],
  );

  return { state, toggle, stop };
}
