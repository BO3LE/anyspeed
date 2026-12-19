/**
 * One frame of a performance: from the audio clock to everything the model is told to do.
 *
 * The mouth and the expressions are functions of the time alone (visemes.ts, expression.ts). The only
 * thing remembered between frames is how far the performer is between resting and singing, so that
 * pressing pause relaxes the face over a moment instead of freezing it mid-word.
 */
import { blinkAt } from "./blink";
import { MediaClock } from "./clock";
import type { ExpressionTrack, VisemeTrack } from "./contract";
import { expressionAt, type ExpressionPose, type ExpressionPreset } from "./expression";
import { MOUTH_LEAD_S, VISEME_COUNT, mouthAt } from "./visemes";

/** Seconds to come alive when playback starts, and to relax when it stops. */
const WAKE_S = 0.08;
const RELAX_S = 0.16;

export interface PerformerState {
  clock: MediaClock;
  /** 0 at rest, 1 while singing. */
  sing: number;
  lastNow: number | null;
  mouth: Float32Array;
}

export function createPerformer(): PerformerState {
  return { clock: new MediaClock(), sing: 0, lastNow: null, mouth: new Float32Array(VISEME_COUNT) };
}

export interface PerformerInput {
  /** `performance.now()`, milliseconds. */
  now: number;
  /** `audio.currentTime` and `audio.playbackRate`, read this frame. */
  mediaTime: number;
  rate: number;
  playing: boolean;
  visemes: VisemeTrack | null;
  expression: ExpressionTrack | null;
  preset: ExpressionPreset;
  /** Makes each persona blink at its own moments. */
  seed: number;
  reducedMotion: boolean;
}

export interface PerformerFrame {
  /** Mouth shape weights, indexed like VISEME_IDS. The same array every frame. */
  mouth: Float32Array;
  pose: ExpressionPose;
  blink: number;
  /** The resting smile; zero while singing, because then the mouth belongs to the viseme track. */
  smile: number;
  /** True once the performer is at rest and nothing will change until playback starts again. */
  settled: boolean;
  /** The audio time this frame was drawn for, seconds (before the mouth's lead). */
  time: number;
}

export function stepPerformer(state: PerformerState, input: PerformerInput): PerformerFrame {
  const dt = state.lastNow === null ? 0 : Math.min(0.1, Math.max(0, (input.now - state.lastNow) / 1000));
  state.lastNow = input.now;
  const t = state.clock.update(input.mediaTime, input.now, input.playing, input.rate);

  const goal = input.playing ? 1 : 0;
  const ease = input.reducedMotion ? 1 : 1 - Math.exp(-dt / (input.playing ? WAKE_S : RELAX_S));
  state.sing += (goal - state.sing) * ease;
  if (Math.abs(goal - state.sing) < 0.004) state.sing = goal;
  const sing = state.sing;

  const mouth = state.mouth;
  if (input.visemes && sing > 0) {
    mouthAt(input.visemes, t + MOUTH_LEAD_S, mouth);
    for (let i = 1; i < mouth.length; i += 1) mouth[i] *= sing;
    mouth[0] = 1 - (1 - mouth[0]) * sing;
  } else {
    mouth.fill(0);
    mouth[0] = 1;
  }

  const pose = expressionAt(sing > 0 ? input.expression : null, t, input.preset, { reducedMotion: input.reducedMotion });
  if (sing < 1) {
    pose.browInnerUp *= sing;
    pose.browOuterUp *= sing;
    pose.browDown *= sing;
    pose.eyeWide *= sing;
    pose.eyeSquint *= sing;
    pose.lidDrop *= sing;
    pose.head = [pose.head[0] * sing, pose.head[1] * sing, pose.head[2] * sing];
  }
  return {
    mouth,
    pose,
    blink: blinkAt(input.now / 1000, input.seed, input.preset.blink_every_s) * sing,
    smile: input.preset.idle_smile * (1 - sing),
    settled: !input.playing && sing === 0,
    time: t,
  };
}
