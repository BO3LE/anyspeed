import { describe, expect, it } from "vitest";
import type { MaqamId, Origin, Performance } from "./contract";
import { groupBySource, maqamName, retuningNote, sameExcerptIn, sourceKey, variantLabel } from "./variants";

let counter = 0;
const make = (title: string, maqam: MaqamId | null, over: { origin?: Origin; track_id?: string | null; start_s?: number; kind?: "library" | "sample" | "recording"; artist?: string | null } = {}): Performance => ({
  schema: "anyspeed.performance/1", id: `p${++counter}`, persona_id: "layan", maqam_id: maqam,
  source: { kind: over.kind ?? "library", title, artist: over.artist ?? "Someone", license: "CC BY 4.0", license_url: null, track_id: over.track_id === undefined ? title : over.track_id, start_s: over.start_s ?? 20, duration_s: 10 },
  audio_url: "audio.mp3", audio_mime: "audio/mpeg", duration_s: 10, visemes_url: "visemes.json", expression_url: null, pitch_url: null,
  origin: over.origin ?? "local", provider: over.origin === "live" || over.origin === "cached" ? "elevenlabs" : "local-dsp",
  credits_estimated: 0, credits_charged: 0, attribution: null, created_at: "2026-12-20T09:00:00Z",
});

describe("sourceKey", () => {
  it("is the same for versions of one excerpt and differs when the song or the cut differs", () => {
    expect(sourceKey(make("A", null))).toBe(sourceKey(make("A", "hijaz")));
    expect(sourceKey(make("A", null))).not.toBe(sourceKey(make("B", null)));
    expect(sourceKey(make("A", null, { start_s: 20 }))).not.toBe(sourceKey(make("A", null, { start_s: 45 })));
  });
  it("falls back to the title and artist when there is no library id", () => {
    const one = make("Take one", null, { kind: "recording", track_id: null, artist: null });
    const same = make("Take one", "rast", { kind: "recording", track_id: null, artist: null });
    const other = make("Take two", null, { kind: "recording", track_id: null, artist: null });
    expect(sourceKey(one)).toBe(sourceKey(same));
    expect(sourceKey(one)).not.toBe(sourceKey(other));
  });
  it("keeps a sample and a library song apart even under the same title", () => {
    expect(sourceKey(make("A", null, { kind: "sample", track_id: null }))).not.toBe(sourceKey(make("A", null, { kind: "library", track_id: null })));
  });
});

describe("groupBySource", () => {
  it("groups by excerpt in order of first appearance, as sung first and then the contract's maqam order", () => {
    const groups = groupBySource([make("A", "saba"), make("B", "hijaz"), make("A", null), make("A", "nahawand"), make("A", "rast")]);
    expect(groups.map((g) => g.title)).toEqual(["A", "B"]);
    expect(groups[0].variants.map((v) => v.maqam_id)).toEqual([null, "nahawand", "rast", "saba"]);
    expect(groups[1].variants.map((v) => v.maqam_id)).toEqual(["hijaz"]);
    expect(groups[0].artist).toBe("Someone");
  });
  it("keeps versions of the same maqam in the order they came in", () => {
    const first = make("A", "hijaz", { origin: "local" });
    const second = make("A", "hijaz", { origin: "cached" });
    expect(groupBySource([first, second])[0].variants.map((v) => v.id)).toEqual([first.id, second.id]);
  });
  it("copes with nothing", () => {
    expect(groupBySource([])).toEqual([]);
  });
});

describe("labels", () => {
  it("names a version by its maqam", () => {
    expect(maqamName(null)).toBe("As sung");
    expect(maqamName("bayati")).toBe("Bayati");
    const [group] = groupBySource([make("A", null), make("A", "bayati")]);
    expect(group.variants.map((v) => variantLabel(v, group))).toEqual(["As sung", "Bayati"]);
  });
  it("adds the origin when two versions share a maqam, and a number when they share the origin too", () => {
    const [group] = groupBySource([make("A", "hijaz", { origin: "local" }), make("A", "hijaz", { origin: "cached" }), make("A", "hijaz", { origin: "local" }), make("A", null)]);
    const labels = group.variants.map((v) => variantLabel(v, group));
    expect(labels).toEqual(["As sung", "Hijaz · local voice 1", "Hijaz · cached", "Hijaz · local voice 2"]);
    expect(new Set(labels).size).toBe(labels.length);
  });
});

describe("what a retuned version is", () => {
  it("says what was changed and what was not", () => {
    const note = retuningNote({ maqam_id: "bayati", provider: "local-dsp" });
    expect(note).toContain("maqam Bayati");
    expect(note).toContain("still the original song's");
  });

  it("says nothing for a version as sung, or for a synthesiser sample written on the maqam's degrees", () => {
    expect(retuningNote({ maqam_id: null, provider: "elevenlabs" })).toBeNull();
    expect(retuningNote({ maqam_id: "hijaz", provider: "mock" })).toBeNull();
  });
});

describe("another persona's version of the same excerpt", () => {
  it("prefers the same maqam, then any version of the excerpt", () => {
    const hijaz = make("A", "hijaz");
    const sung = make("A", null);
    const other = make("B", "hijaz");
    expect(sameExcerptIn([other, sung, hijaz], make("A", "hijaz"))).toEqual({ exact: hijaz, any: hijaz });
    expect(sameExcerptIn([other, sung], make("A", "hijaz"))).toEqual({ exact: null, any: sung });
  });
  it("finds nothing when the excerpt was never made, or was cut somewhere else", () => {
    expect(sameExcerptIn([make("B", null)], make("A", null))).toEqual({ exact: null, any: null });
    expect(sameExcerptIn([make("A", null, { start_s: 5 })], make("A", null, { start_s: 20 }))).toEqual({ exact: null, any: null });
    expect(sameExcerptIn([], make("A", null))).toEqual({ exact: null, any: null });
  });
});
