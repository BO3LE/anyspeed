"use client";

import { useCallback, useState } from "react";
import {
  clampPitch,
  clampSpeed,
  LINKED_MAX_SPEED,
  LINKED_MIN_SPEED,
  resamplePitch,
  resampleSpeed,
  roundPitch,
} from "./speeds";

export interface SpeedPitch {
  speed: number;
  pitchSt: number;
  /** Pitch follows speed like a record or tape: pitchSt = round(12·log2(speed)). */
  linked: boolean;
}

const twoDecimals = (v: number) => Number(v.toFixed(2));

/** Pure transitions, exported for tests. */
export function withSpeed(s: SpeedPitch, speed: number): SpeedPitch {
  if (!s.linked) return { ...s, speed: twoDecimals(clampSpeed(speed)) };
  // The pitch dial only reaches ±6 st, so a linked speed stops where the pitch would.
  const next = twoDecimals(Math.min(LINKED_MAX_SPEED, Math.max(LINKED_MIN_SPEED, speed)));
  return { ...s, speed: next, pitchSt: clampPitch(resamplePitch(next)) };
}

export function withPitch(s: SpeedPitch, pitchSt: number): SpeedPitch {
  const pitch = roundPitch(pitchSt);
  if (!s.linked) return { ...s, pitchSt: pitch };
  return { ...s, pitchSt: pitch, speed: twoDecimals(clampSpeed(resampleSpeed(pitch))) };
}

export function withLinked(s: SpeedPitch, linked: boolean): SpeedPitch {
  return linked ? withSpeed({ ...s, linked: true }, s.speed) : { ...s, linked: false };
}

/** Speed + pitch state for the dial, with the "link pitch to speed" coupling built in. */
export function useSpeedPitch(initial: { speed: number; pitchSt?: number } = { speed: 1 }) {
  const [state, setState] = useState<SpeedPitch>({ speed: initial.speed, pitchSt: initial.pitchSt ?? 0, linked: false });
  const setSpeed = useCallback((speed: number) => setState((s) => withSpeed(s, speed)), []);
  const setPitch = useCallback((pitchSt: number) => setState((s) => withPitch(s, pitchSt)), []);
  const setLinked = useCallback((linked: boolean) => setState((s) => withLinked(s, linked)), []);
  return { ...state, setSpeed, setPitch, setLinked };
}
