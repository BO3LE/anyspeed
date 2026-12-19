import { existsSync, readFileSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { PERSONA_IDS, VISEME_IDS } from "./contract";
import { STAGE_PERSONAS, avatarProblems, personaById } from "./personas";
import { EXPRESSION_KEYS } from "./rig";

const REPO = fileURLToPath(new URL("../../../../..", import.meta.url));
const PUBLIC = fileURLToPath(new URL("../../../public", import.meta.url));
const MAX_MODEL_BYTES = 5_000_000;

/** The JSON part of a .glb file. */
function glbJson(path: string) {
  const data = readFileSync(path);
  expect(data.toString("latin1", 0, 4)).toBe("glTF");
  const length = data.readUInt32LE(12);
  expect(data.toString("latin1", 16, 20)).toBe("JSON");
  return JSON.parse(data.toString("utf8", 20, 20 + length)) as {
    meshes: { name: string; weights?: number[]; extras?: { targetNames?: string[] } }[];
    nodes: { name?: string; rotation?: number[] }[];
    images?: unknown[];
    extensionsRequired?: string[];
  };
}

describe("the persona list", () => {
  it("has the four personas of the contract, in order", () => {
    expect(STAGE_PERSONAS.map((p) => p.persona.id)).toEqual([...PERSONA_IDS]);
    expect(STAGE_PERSONAS.map((p) => p.persona.order)).toEqual([1, 2, 3, 4]);
    expect(personaById("nova").persona.name).toBe("Nova");
  });

  it("is an exact copy of personas/<id>/persona.json and avatar.json", () => {
    for (const { persona, avatar } of STAGE_PERSONAS) {
      const folder = `${REPO}/personas/${persona.id}`;
      if (!existsSync(folder)) continue; // a build from apps/web alone has no originals to compare with
      expect(persona).toEqual(JSON.parse(readFileSync(`${folder}/persona.json`, "utf8")));
      expect(avatar).toEqual(JSON.parse(readFileSync(`${folder}/avatar.json`, "utf8")));
    }
  });

  it("holds valid avatars with distinct colours, each marked as fictional", () => {
    for (const { persona, avatar } of STAGE_PERSONAS) {
      expect(avatarProblems(avatar)).toEqual([]);
      expect(avatar.persona_id).toBe(persona.id);
      expect(persona.fictional).toBe(true);
      expect(avatar.source.third_party_assets).toEqual([]);
    }
    expect(new Set(STAGE_PERSONAS.map((p) => p.avatar.colors.accent)).size).toBe(4);
  });

  it("notices a broken avatar file", () => {
    const good = STAGE_PERSONAS[0].avatar;
    expect(avatarProblems({ ...good, model_url: "https://elsewhere.example/model.glb" })).toHaveLength(1);
    expect(avatarProblems({ ...good, colors: { ...good.colors, accent: "gold" } })).toHaveLength(1);
    expect(avatarProblems({ ...good, expression: { ...good.expression, head_sway: 2 } })).toHaveLength(1);
    expect(avatarProblems({ ...good, expression: { ...good.expression, blink_every_s: [5, 3] } })).toHaveLength(1);
    expect(avatarProblems(null)).toEqual(["not an object"]);
  });
});

describe("the models the site ships", () => {
  it.each([...PERSONA_IDS])("%s.glb is under 5 MB and has every shape key and bone the Stage drives", (id) => {
    const { avatar } = personaById(id);
    const path = `${PUBLIC}${avatar.model_url}`;
    expect(existsSync(path)).toBe(true);
    expect(statSync(path).size).toBeLessThan(MAX_MODEL_BYTES);
    const gltf = glbJson(path);
    const targets = new Set(gltf.meshes.flatMap((m) => m.extras?.targetNames ?? []));
    for (const v of VISEME_IDS) expect(targets.has(`viseme_${v}`)).toBe(true);
    for (const key of EXPRESSION_KEYS) expect(targets.has(key)).toBe(true);
    for (const bone of ["Chest", "Neck", "Head"]) {
      const node = gltf.nodes.find((n) => n.name === bone);
      expect(node).toBeDefined();
      // upright at rest, so the Stage can turn it with plain angles
      expect(Math.abs(Math.abs(node!.rotation?.[3] ?? 1) - 1)).toBeLessThan(1e-4);
    }
    // No shape key is applied at rest: a model exported with its keys switched on opens every mouth shape at once.
    for (const mesh of gltf.meshes) expect((mesh.weights ?? []).every((w) => w === 0)).toBe(true);
    expect(gltf.images ?? []).toEqual([]);
    expect(gltf.extensionsRequired ?? []).toEqual([]);
    expect(avatar.poster_url).toBe(`/stage/posters/${id}.webp`);
    expect(existsSync(`${PUBLIC}${avatar.poster_url}`)).toBe(true);
  });
});
