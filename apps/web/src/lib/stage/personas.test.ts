import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { PERSONA_IDS, VISEME_IDS } from "./contract";
import bundle from "./personas.json";
import { STAGE_PERSONAS, avatarProblems, personaById, personaProblems, readPersonaBundle } from "./personas";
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
  it("has the built-in personas of the contract, in the order they ask for", () => {
    const ids = STAGE_PERSONAS.map((p) => p.persona.id);
    for (const id of PERSONA_IDS) expect(ids).toContain(id);
    const orders = STAGE_PERSONAS.map((p) => p.persona.order);
    expect(orders).toEqual([...orders].sort((a, b) => a - b));
    expect(ids.filter((id) => (PERSONA_IDS as readonly string[]).includes(id))).toEqual([...PERSONA_IDS]);
    expect(personaById("nova").persona.name).toBe("Nova");
  });

  it("is an exact copy of every personas/<id>/ folder that has both files", () => {
    const root = `${REPO}/personas`;
    if (!existsSync(root)) return; // a build from apps/web alone has no originals to compare with
    const folders = readdirSync(root).filter((name) => existsSync(`${root}/${name}/persona.json`) && existsSync(`${root}/${name}/avatar.json`));
    // A folder missing here means assets/avatars/write_avatar_json.py has not been run since it was added.
    expect(STAGE_PERSONAS.map((p) => p.persona.id).sort()).toEqual(folders.sort());
    for (const { persona, avatar } of STAGE_PERSONAS) {
      expect(persona).toEqual(JSON.parse(readFileSync(`${root}/${persona.id}/persona.json`, "utf8")));
      expect(avatar).toEqual(JSON.parse(readFileSync(`${root}/${persona.id}/avatar.json`, "utf8")));
    }
  });

  it("holds valid avatars with distinct colours, each marked as fictional", () => {
    for (const { persona, avatar } of STAGE_PERSONAS) {
      expect(avatarProblems(avatar)).toEqual([]);
      expect(avatar.persona_id).toBe(persona.id);
      expect(persona.fictional).toBe(true);
      expect(avatar.source.third_party_assets).toEqual([]);
    }
    expect(new Set(STAGE_PERSONAS.map((p) => p.avatar.colors.accent)).size).toBe(STAGE_PERSONAS.length);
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

describe("a fifth persona", () => {
  // A made-up character that exists only in this test: the cast is data, so this needs no change to the code.
  const zayn = STAGE_PERSONAS.find((p) => p.persona.id === "zayn")!;
  const guest = {
    persona: { schema: "anyspeed.persona/1", id: "guest-five", name: "Guest", style: "Test voice", voice_brief: "made up for a test", order: 2.5, fictional: true },
    avatar: { ...zayn.avatar, persona_id: "guest-five", model_url: "/models/personas/guest-five.glb", poster_url: null },
  };
  const withGuest = (change: object = {}, avatarChange: object = {}) => ({
    personas: [...bundle.personas, { persona: { ...guest.persona, ...change }, avatar: { ...guest.avatar, ...avatarChange } }],
  });

  it("joins the cast from the data alone, at the place its order asks for", () => {
    const cast = readPersonaBundle(withGuest());
    expect(cast.map((p) => p.persona.id)).toEqual(["rashed", "layan", "guest-five", "zayn", "nova"]);
    expect(cast[2].avatar.model_url).toBe("/models/personas/guest-five.glb");
    expect(avatarProblems(guest.avatar)).toEqual([]);
    expect(personaProblems(guest.persona)).toEqual([]);
  });

  it("is refused, by name, when its files are wrong", () => {
    expect(() => readPersonaBundle(withGuest({ id: "Guest Five" }))).toThrow(/entry 5: .*is not a persona id/);
    expect(() => readPersonaBundle(withGuest({}, { persona_id: "zayn" }))).toThrow(/guest-five: avatar\.json is for "zayn"/);
    expect(() => readPersonaBundle(withGuest({ fictional: false }))).toThrow(/guest-five: persona\.json: fictional must be true/);
    expect(() => readPersonaBundle(withGuest({}, { model_url: "guest.fbx" }))).toThrow(/guest-five: avatar\.json: model_url/);
    expect(() => readPersonaBundle(withGuest({ id: "zayn" }, { persona_id: "zayn" }))).toThrow(/zayn: listed twice/);
    expect(() => readPersonaBundle({ personas: [] })).toThrow(/no personas/);
  });

  it("can have any well-formed id, and no other", () => {
    for (const id of ["guest-five", "ab", "voice2"]) expect(avatarProblems({ ...guest.avatar, persona_id: id })).toEqual([]);
    for (const id of ["Guest", "a", "5th", "guest five", "", null]) expect(avatarProblems({ ...guest.avatar, persona_id: id })).toHaveLength(1);
  });
});

describe("the models the site ships", () => {
  it.each(STAGE_PERSONAS.map((p) => p.persona.id))("%s.glb is under 5 MB and has every shape key and bone the Stage drives", (id) => {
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
