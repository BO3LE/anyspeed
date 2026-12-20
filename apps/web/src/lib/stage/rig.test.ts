import { Bone, Group, Mesh, Quaternion } from "three";
import { describe, expect, it } from "vitest";
import { VISEME_IDS } from "./contract";
import { REST_POSE } from "./expression";
import { EXPRESSION_KEYS, applyExpression, applyMouth, bindRig } from "./rig";

function model(names: readonly string[], withBones = true) {
  const root = new Group();
  const make = () => {
    const mesh = new Mesh();
    mesh.morphTargetDictionary = Object.fromEntries(names.map((n, i) => [n, i]));
    mesh.morphTargetInfluences = names.map(() => 0);
    root.add(mesh);
    return mesh;
  };
  const a = make();
  const b = make(); // a model's face is several meshes sharing the same keys
  const plain = new Mesh();
  root.add(plain);
  let head: Bone | null = null;
  let neck: Bone | null = null;
  if (withBones) {
    neck = new Bone();
    neck.name = "Neck";
    head = new Bone();
    head.name = "Head";
    head.quaternion.setFromAxisAngle({ x: 0, y: 1, z: 0 } as never, 0.3); // a rest pose that is not the identity
    neck.add(head);
    root.add(neck);
  }
  return { root, a, b, head, neck };
}

const ALL = [...VISEME_IDS.map((id) => `viseme_${id}`), ...EXPRESSION_KEYS];

describe("bindRig", () => {
  it("finds every key on every mesh that has it, and the bones", () => {
    const { root, head, neck } = model(ALL);
    const rig = bindRig(root);
    expect(rig.missing).toEqual([]);
    expect(rig.visemes).toHaveLength(VISEME_IDS.length);
    expect(rig.visemes.every((slots) => slots.length === 2)).toBe(true);
    expect(rig.head).toBe(head);
    expect(rig.neck).toBe(neck);
  });

  it("starts from the rest shape, whatever weights the file carried", () => {
    const { root, a, b } = model([...ALL, "jawOpen"]);
    a.morphTargetInfluences!.fill(1);
    b.morphTargetInfluences!.fill(0.4);
    bindRig(root);
    expect(a.morphTargetInfluences!.every((w) => w === 0)).toBe(true);
    expect(b.morphTargetInfluences!.every((w) => w === 0)).toBe(true); // jawOpen too, which nothing drives
  });

  it("says what a model lacks and still works", () => {
    const { root, a } = model(["viseme_aa", "eyeBlinkLeft"], false);
    const rig = bindRig(root);
    expect(rig.missing).toContain("viseme_PP");
    expect(rig.missing).toContain("eyeBlinkRight");
    expect(rig.missing).toContain("Head");
    expect(rig.missing).not.toContain("viseme_aa");
    const weights = new Float32Array(VISEME_IDS.length);
    weights[VISEME_IDS.indexOf("aa")] = 0.7;
    applyMouth(rig, weights);
    applyExpression(rig, { ...REST_POSE, head: [0.1, 0.1, 0.1] }, 1);
    expect(a.morphTargetInfluences![0]).toBeCloseTo(0.7, 6);
    expect(a.morphTargetInfluences![1]).toBe(1);
  });
});

describe("applying", () => {
  it("writes mouth weights to the viseme keys only", () => {
    const { root, a, b } = model(ALL);
    const rig = bindRig(root);
    const weights = new Float32Array(VISEME_IDS.length).map((_, i) => i / 20);
    applyMouth(rig, weights);
    VISEME_IDS.forEach((_, i) => {
      expect(a.morphTargetInfluences![i]).toBeCloseTo(i / 20, 6);
      expect(b.morphTargetInfluences![i]).toBeCloseTo(i / 20, 6);
    });
    for (let i = VISEME_IDS.length; i < ALL.length; i += 1) expect(a.morphTargetInfluences![i]).toBe(0);
  });

  it("closes the lids along their curve and never writes a viseme key", () => {
    const { root, a } = model(ALL);
    const rig = bindRig(root);
    const at = (name: string) => a.morphTargetInfluences![ALL.indexOf(name)];
    applyExpression(rig, { ...REST_POSE, eyeWide: 0.8, browInnerUp: 0.6, head: [0, 0, 0] }, 0.5);
    expect(at("eyeBlinkLeft")).toBe(0.5);
    expect(at("eyeBlinkRight_arc")).toBe(1);
    expect(at("eyeWideLeft")).toBeCloseTo(0.4, 6); // a closing eye is not also held wide
    expect(at("browInnerUp")).toBeCloseTo(0.6, 6);
    VISEME_IDS.forEach((id) => expect(at(`viseme_${id}`)).toBe(0));
    applyExpression(rig, { ...REST_POSE, lidDrop: 0.7, head: [0, 0, 0] }, 0.2);
    expect(at("eyeBlinkLeft")).toBe(0.7); // the more closed of blink and lowered lids wins
  });

  it("turns the head from its rest pose, shares the turn with the neck, and comes back", () => {
    const { root, head, neck } = model(ALL);
    const rig = bindRig(root);
    const rest = head!.quaternion.clone();
    applyExpression(rig, { ...REST_POSE, head: [0.1, 0.2, 0.05] }, 0);
    const headTurn = 2 * Math.acos(Math.min(1, Math.abs(head!.quaternion.dot(rest))));
    const neckTurn = 2 * Math.acos(Math.min(1, Math.abs(neck!.quaternion.dot(new Quaternion()))));
    expect(headTurn).toBeGreaterThan(neckTurn);
    expect(neckTurn).toBeGreaterThan(0.01);
    applyExpression(rig, REST_POSE, 0);
    expect(head!.quaternion.angleTo(rest)).toBeLessThan(1e-6);
    expect(neck!.quaternion.angleTo(new Quaternion())).toBeLessThan(1e-6);
  });
});
