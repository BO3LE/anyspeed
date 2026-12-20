/**
 * One song, several versions: the same excerpt as sung and in each maqam it was retuned to.
 *
 * The Stage lists songs, not files. Under the chosen song it offers the versions that exist, so the
 * maqam picker never promises a version nobody has made.
 */
import { MAQAM_IDS, type MaqamId, type Performance } from "./contract";

export interface SourceGroup<T extends Performance> {
  key: string;
  title: string;
  artist: string | null;
  /** As sung first, then the maqamat in the contract's order; within one maqam, in the order given. */
  variants: T[];
}

/** What makes two performances versions of the same excerpt: the same source, cut at the same place. */
export function sourceKey(performance: Pick<Performance, "source">): string {
  const { kind, track_id, title, artist, start_s } = performance.source;
  const what = track_id ? `track:${track_id}` : `title:${title}|${artist ?? ""}`;
  return `${kind}|${what}|${Number.isFinite(start_s) ? (start_s as number).toFixed(2) : "0.00"}`;
}

const rank = (id: MaqamId | null): number => (id === null ? -1 : MAQAM_IDS.indexOf(id));

/** Group performances by excerpt, keeping the order in which the excerpts first appear. */
export function groupBySource<T extends Performance>(performances: readonly T[]): SourceGroup<T>[] {
  const groups = new Map<string, SourceGroup<T>>();
  for (const performance of performances) {
    const key = sourceKey(performance);
    let group = groups.get(key);
    if (!group) {
      group = { key, title: performance.source.title, artist: performance.source.artist ?? null, variants: [] };
      groups.set(key, group);
    }
    group.variants.push(performance);
  }
  for (const group of groups.values()) {
    // Array.prototype.sort is stable, so versions of one maqam keep the order they came in.
    group.variants.sort((a, b) => rank(a.maqam_id) - rank(b.maqam_id));
  }
  return [...groups.values()];
}

/**
 * Another persona's version of the same excerpt: `exact` in the same maqam, `any` in whichever maqam
 * exists (the same one first). Both null when that persona has never sung this excerpt.
 */
export function sameExcerptIn<T extends Performance>(mine: readonly T[], reference: Pick<Performance, "source" | "maqam_id">): { exact: T | null; any: T | null } {
  const key = sourceKey(reference);
  const versions = mine.filter((performance) => sourceKey(performance) === key);
  const exact = versions.find((performance) => performance.maqam_id === reference.maqam_id) ?? null;
  return { exact, any: exact ?? versions[0] ?? null };
}

export function maqamName(id: MaqamId | null): string {
  return id === null ? "As sung" : id.charAt(0).toUpperCase() + id.slice(1);
}

const ORIGIN_WORDS: Record<Performance["origin"], string> = { live: "live", cached: "cached", local: "local voice", mock: "mock" };

/**
 * The words on a version's button: the maqam, and the origin too when two versions of the same maqam
 * exist (a local one and a converted one, say), so that no two buttons read the same.
 */
export function variantLabel<T extends Performance>(variant: T, group: SourceGroup<T>): string {
  const name = maqamName(variant.maqam_id);
  const same = group.variants.filter((other) => other.maqam_id === variant.maqam_id);
  if (same.length < 2) return name;
  const word = ORIGIN_WORDS[variant.origin];
  const twins = same.filter((other) => other.origin === variant.origin);
  return twins.length < 2 ? `${name} · ${word}` : `${name} · ${word} ${twins.indexOf(variant) + 1}`;
}

/**
 * What "retuned to a maqam" means and does not mean, for the listener. Null for a performance as sung and
 * for a synthesiser sample, which was written on the maqam's degrees and not retuned from anything.
 */
export function retuningNote(performance: Pick<Performance, "maqam_id" | "provider">): string | null {
  if (!performance.maqam_id || performance.provider === "mock") return null;
  return `Retuned to maqam ${maqamName(performance.maqam_id)}: each sung note is moved onto the maqam's intervals. The melody's path, its phrases and its modulations are still the original song's.`;
}
