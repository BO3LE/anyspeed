/**
 * The bridge between the numbers (mouth weights, expression pose) and a loaded model.
 *
 * A model built by assets/avatars has shape keys named `viseme_<id>` plus ARKit-style expression keys,
 * and three bones: Chest, Neck, Head. Binding looks them up once; applying is then a few array writes.
 * A model that lacks some of them still works: whatever is missing is simply not driven.
 */
import { Euler, Quaternion, type Object3D } from "three";
import { lidArc } from "./blink";
import { VISEME_IDS } from "./contract";
import type { ExpressionPose } from "./expression";

interface Slot {
  influences: number[];
  index: number;
}

export const EXPRESSION_KEYS = [
  "eyeBlinkLeft", "eyeBlinkRight", "eyeBlinkLeft_arc", "eyeBlinkRight_arc", "eyeWideLeft", "eyeWideRight", "eyeSquintLeft", "eyeSquintRight",
  "browInnerUp", "browDownLeft", "browDownRight", "browOuterUpLeft", "browOuterUpRight", "mouthSmileLeft", "mouthSmileRight",
] as const;
export type ExpressionKey = (typeof EXPRESSION_KEYS)[number];

export interface StageRig {
  root: Object3D;
  /** One list of slots per viseme, in VISEME_IDS order. */
  visemes: Slot[][];
  keys: Record<ExpressionKey, Slot[]>;
  head: Object3D | null;
  neck: Object3D | null;
  headRest: Quaternion;
  neckRest: Quaternion;
  /** Names the model does not have, for a warning. */
  missing: string[];
}

interface MorphMesh extends Object3D {
  morphTargetDictionary?: Record<string, number>;
  morphTargetInfluences?: number[];
}

export function bindRig(root: Object3D): StageRig {
  const meshes: MorphMesh[] = [];
  root.traverse((object) => {
    const mesh = object as MorphMesh;
    if (mesh.morphTargetDictionary && mesh.morphTargetInfluences) {
      meshes.push(mesh);
      // Start from the rest shape, whatever weights the file carried: keys nobody drives must stay off.
      mesh.morphTargetInfluences.fill(0);
    }
  });
  const slotsFor = (name: string): Slot[] => {
    const slots: Slot[] = [];
    for (const mesh of meshes) {
      const index = mesh.morphTargetDictionary![name];
      if (index !== undefined) slots.push({ influences: mesh.morphTargetInfluences!, index });
    }
    return slots;
  };
  const visemes = VISEME_IDS.map((id) => slotsFor(`viseme_${id}`));
  const keys = Object.fromEntries(EXPRESSION_KEYS.map((key) => [key, slotsFor(key)])) as Record<ExpressionKey, Slot[]>;
  const head = root.getObjectByName("Head") ?? null;
  const neck = root.getObjectByName("Neck") ?? null;
  const missing = [
    ...VISEME_IDS.filter((_, i) => visemes[i].length === 0).map((id) => `viseme_${id}`),
    ...EXPRESSION_KEYS.filter((key) => keys[key].length === 0),
    ...(head ? [] : ["Head"]),
  ];
  return {
    root, visemes, keys, head, neck, missing,
    headRest: head ? head.quaternion.clone() : new Quaternion(),
    neckRest: neck ? neck.quaternion.clone() : new Quaternion(),
  };
}

function write(slots: Slot[], value: number): void {
  for (let i = 0; i < slots.length; i += 1) slots[i].influences[slots[i].index] = value;
}

/** Mouth shapes, indexed like VISEME_IDS. `sil` is the rest shape and needs no key. */
export function applyMouth(rig: StageRig, weights: ArrayLike<number>): void {
  for (let i = 0; i < rig.visemes.length; i += 1) write(rig.visemes[i], weights[i]);
}

const euler = new Euler();
const turn = new Quaternion();
/** The neck carries this share of the head's movement, so the head does not swivel on a fixed post. */
const NECK_SHARE = 0.35;

/** Brows, eyes and head. `blink` is how closed the eyes are from blinking alone, 0..1. */
export function applyExpression(rig: StageRig, pose: ExpressionPose, blink: number, smile: number = 0): void {
  const lid = Math.min(1, Math.max(blink, pose.lidDrop));
  const arc = lidArc(lid);
  const k = rig.keys;
  write(k.eyeBlinkLeft, lid);
  write(k.eyeBlinkRight, lid);
  write(k.eyeBlinkLeft_arc, arc);
  write(k.eyeBlinkRight_arc, arc);
  const open = 1 - lid;
  write(k.eyeWideLeft, pose.eyeWide * open);
  write(k.eyeWideRight, pose.eyeWide * open);
  write(k.eyeSquintLeft, pose.eyeSquint);
  write(k.eyeSquintRight, pose.eyeSquint);
  write(k.browInnerUp, pose.browInnerUp);
  write(k.browOuterUpLeft, pose.browOuterUp);
  write(k.browOuterUpRight, pose.browOuterUp);
  write(k.browDownLeft, pose.browDown);
  write(k.browDownRight, pose.browDown);
  write(k.mouthSmileLeft, smile);
  write(k.mouthSmileRight, smile);

  const [x, y, z] = pose.head;
  if (rig.head) {
    euler.set(x * (1 - NECK_SHARE), y * (1 - NECK_SHARE), z * (1 - NECK_SHARE), "YXZ");
    rig.head.quaternion.copy(rig.headRest).multiply(turn.setFromEuler(euler));
  }
  if (rig.neck) {
    euler.set(x * NECK_SHARE, y * NECK_SHARE, z * NECK_SHARE, "YXZ");
    rig.neck.quaternion.copy(rig.neckRest).multiply(turn.setFromEuler(euler));
  }
}
