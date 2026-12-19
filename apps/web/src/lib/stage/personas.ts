/**
 * The four personas as the Stage needs them: who they are (personas/<id>/persona.json) and how their
 * avatar looks and behaves (personas/<id>/avatar.json, schema anyspeed.persona.avatar/1).
 *
 * personas.json next to this file is a copy of those files, written by assets/avatars/write_avatar_json.py,
 * because the website is built from apps/web alone. A test fails when the copy and the originals differ.
 */
import { PERSONA_IDS, type Persona, type PersonaId } from "./contract";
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
  if (!PERSONA_IDS.includes(a.persona_id as PersonaId)) problems.push(`unknown persona "${String(a.persona_id)}"`);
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

export const STAGE_PERSONAS: readonly StagePersona[] = bundle.personas as unknown as StagePersona[];

export function personaById(id: PersonaId): StagePersona {
  const found = STAGE_PERSONAS.find((p) => p.persona.id === id);
  if (!found) throw new Error(`no persona "${id}"`);
  return found;
}
