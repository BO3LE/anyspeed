/**
 * The personas as the Stage needs them: who they are (personas/<id>/persona.json) and how their
 * avatar looks and behaves (personas/<id>/avatar.json, schema anyspeed.persona.avatar/1).
 *
 * personas.json next to this file is a copy of those files, written by assets/avatars/write_avatar_json.py,
 * because the website is built from apps/web alone. A test fails when the copy and the originals differ.
 *
 * The cast is whatever that data holds. A new character is a new folder under personas/ with the two files
 * and a model; running the script puts it in the copy, and nothing in the code names the four built-in ones.
 */
import { isPersonaId, type Persona, type PersonaId } from "./contract";
import type { ExpressionPreset } from "./expression";
import bundle from "./personas.json";

/** personas/<id>/avatar.json. Addresses are paths on the website, from its root. */
export interface AvatarSpec {
  schema: "anyspeed.persona.avatar/1";
  persona_id: PersonaId;
  /** The .glb model. */
  model_url: string;
  /** A still image for places without 3D, or null when none has been rendered yet. */
  poster_url: string | null;
  /** What the avatar looks like, in words: the text alternative for the 3D view. */
  description: string;
  colors: {
    /** The persona's own colour, taken from its clothes. */
    accent: string;
    /** A dark shade of it for the stage behind the avatar. */
    backdrop: string;
    /** A light shade of it for the rim light and the glow. */
    glow: string;
  };
  expression: ExpressionPreset;
  source: { generator: string; tool: string; third_party_assets: string[] };
}

export interface StagePersona {
  persona: Persona;
  avatar: AvatarSpec;
}

const HEX = /^#[0-9A-Fa-f]{6}$/;
const UNIT_KEYS = ["brow_pitch", "brow_energy", "brow_furrow", "eye_wide", "eye_squint", "lid_drop", "idle_smile"] as const;
const ANGLE_KEYS = ["head_nod", "head_lift", "head_sway", "head_tilt"] as const;

/** Check an avatar.json. Returns what is wrong with it, or an empty list. */
export function avatarProblems(value: unknown): string[] {
  const problems: string[] = [];
  const a = value as Partial<AvatarSpec> | null;
  if (!a || typeof a !== "object") return ["not an object"];
  if (a.schema !== "anyspeed.persona.avatar/1") problems.push("wrong or missing schema");
  if (!isPersonaId(a.persona_id)) problems.push(`"${String(a.persona_id)}" is not a persona id`);
  if (typeof a.model_url !== "string" || !a.model_url.startsWith("/") || !a.model_url.endsWith(".glb")) problems.push("model_url must be a site path to a .glb");
  if (a.poster_url !== null && (typeof a.poster_url !== "string" || !a.poster_url.startsWith("/"))) problems.push("poster_url must be a site path or null");
  if (typeof a.description !== "string" || a.description.length < 20) problems.push("description is missing");
  for (const key of ["accent", "backdrop", "glow"] as const) {
    if (!HEX.test(a.colors?.[key] ?? "")) problems.push(`colors.${key} is not a #RRGGBB colour`);
  }
  const e = a.expression;
  if (!e || typeof e !== "object") return [...problems, "expression is missing"];
  for (const key of UNIT_KEYS) if (!(e[key] >= 0 && e[key] <= 1)) problems.push(`expression.${key} must be between 0 and 1`);
  for (const key of ANGLE_KEYS) if (!(e[key] >= 0 && e[key] <= 0.2)) problems.push(`expression.${key} must be between 0 and 0.2 radians`);
  if (!(e.sway_hz > 0 && e.sway_hz <= 1)) problems.push("expression.sway_hz must be above 0 and at most 1");
  const gaps = e.blink_every_s;
  if (!Array.isArray(gaps) || gaps.length !== 2 || !(gaps[0] >= 1 && gaps[1] > gaps[0])) problems.push("expression.blink_every_s must be [shortest, longest] with shortest at least 1 s");
  return problems;
}

/** Check a persona.json. Returns what is wrong with it, or an empty list. */
export function personaProblems(value: unknown): string[] {
  const problems: string[] = [];
  const p = value as Partial<Persona> | null;
  if (!p || typeof p !== "object") return ["not an object"];
  if (p.schema !== "anyspeed.persona/1") problems.push("wrong or missing schema");
  if (!isPersonaId(p.id)) problems.push(`"${String(p.id)}" is not a persona id`);
  for (const key of ["name", "style", "voice_brief"] as const) {
    if (typeof p[key] !== "string" || p[key] === "") problems.push(`${key} is missing`);
  }
  if (typeof p.order !== "number" || !Number.isFinite(p.order)) problems.push("order must be a number");
  if (p.fictional !== true) problems.push("fictional must be true: every persona is an invented character");
  return problems;
}

/**
 * The cast from a bundle of persona and avatar files, in the order the personas ask for.
 * Throws on the first thing that is wrong, naming the persona: a broken file should stop the build,
 * not show up later as an empty stage.
 */
export function readPersonaBundle(value: unknown): StagePersona[] {
  const rows = (value as { personas?: unknown } | null)?.personas;
  if (!Array.isArray(rows) || rows.length === 0) throw new Error("persona bundle: no personas");
  const seen = new Set<string>();
  const cast = rows.map((row, index) => {
    const { persona, avatar } = (row ?? {}) as Partial<StagePersona>;
    const who = isPersonaId(persona?.id) ? persona.id : `entry ${index + 1}`;
    const problems = [...personaProblems(persona).map((p) => `persona.json: ${p}`), ...avatarProblems(avatar).map((p) => `avatar.json: ${p}`)];
    if (problems.length === 0 && avatar!.persona_id !== persona!.id) problems.push(`avatar.json is for "${avatar!.persona_id}"`);
    if (problems.length === 0 && seen.has(persona!.id)) problems.push("listed twice");
    if (problems.length > 0) throw new Error(`persona bundle, ${who}: ${problems.join("; ")}`);
    seen.add(persona!.id);
    return { persona: persona!, avatar: avatar! };
  });
  return cast.sort((a, b) => a.persona.order - b.persona.order || a.persona.id.localeCompare(b.persona.id));
}

export const STAGE_PERSONAS: readonly StagePersona[] = readPersonaBundle(bundle);

export function personaById(id: PersonaId): StagePersona {
  const found = STAGE_PERSONAS.find((p) => p.persona.id === id);
  if (!found) throw new Error(`no persona "${id}"`);
  return found;
}
