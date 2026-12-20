import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { MAX_PREVIEW_SECONDS, PERSONA_IDS } from "./contract";
import { ManifestError, loadIndex, loadStageIndex, loadTracks, packIndexUrl, parseExpressionTrack, parseIndex, parsePerformance, parseVisemeTrack, performancesFor, resolveUrl, SAMPLES_INDEX_URL } from "./manifest";

const PUBLIC = fileURLToPath(new URL("../../../public", import.meta.url));
/** Reads the site's own files as the browser would fetch them. */
const fromDisk = async (url: string): Promise<unknown> => JSON.parse(readFileSync(`${PUBLIC}${url}`, "utf8"));

const valid = () => ({
  schema: "anyspeed.performance/1", id: "x", persona_id: "zayn", maqam_id: null,
  source: { kind: "sample", title: "t", artist: null, license: "CC0-1.0", license_url: null, track_id: null, start_s: 0, duration_s: 3 },
  audio_url: "audio.mp3", audio_mime: "audio/mpeg", duration_s: 3, visemes_url: "visemes.json", expression_url: "expression.json", pitch_url: null,
  origin: "mock", provider: "mock", credits_estimated: 0, credits_charged: 0, attribution: null, created_at: "2026-12-19T21:00:00Z",
});

describe("resolveUrl", () => {
  it("resolves against the manifest's folder and keeps site paths site-relative", () => {
    expect(resolveUrl("audio.mp3", "/stage/samples/a/performance.json")).toBe("/stage/samples/a/audio.mp3");
    expect(resolveUrl("../b/v.json", "/stage/samples/a/performance.json")).toBe("/stage/samples/b/v.json");
    expect(resolveUrl("/elsewhere/x.json", "/stage/samples/a/performance.json")).toBe("/elsewhere/x.json");
  });
  it("keeps absolute http(s) links and resolves against absolute manifests", () => {
    expect(resolveUrl("https://example.org/a.mp3", "/m.json")).toBe("https://example.org/a.mp3");
    expect(resolveUrl("audio.wav", "http://127.0.0.1:8100/jobs/7/performance.json")).toBe("http://127.0.0.1:8100/jobs/7/audio.wav");
  });
  it("refuses anything that is not http(s)", () => {
    expect(() => resolveUrl("javascript:alert(1)", "/m.json")).toThrow(ManifestError);
    expect(() => resolveUrl("data:audio/mpeg;base64,AAAA", "/m.json")).toThrow(ManifestError);
    expect(() => resolveUrl("", "/m.json")).toThrow(ManifestError);
  });
});

describe("parsing", () => {
  it("reads an index", () => {
    expect(parseIndex({ schema: "anyspeed.performance-index/1", performances: ["a/performance.json"] }, "/stage/samples/index.json")).toEqual([
      "/stage/samples/a/performance.json",
    ]);
    expect(() => parseIndex({ performances: [] }, "/i.json")).toThrow(/not a performance index/);
  });

  it("reads a performance and resolves its links", () => {
    const p = parsePerformance(valid(), "/stage/samples/x/performance.json");
    expect(p.audio_src).toBe("/stage/samples/x/audio.mp3");
    expect(p.visemes_src).toBe("/stage/samples/x/visemes.json");
    expect(p.expression_src).toBe("/stage/samples/x/expression.json");
    expect(parsePerformance({ ...valid(), expression_url: null }, "/m.json").expression_src).toBeNull();
  });

  it("resolves the original excerpt next to the manifest, and does without one", () => {
    // Contract 1.2: `original_url` is optional. Manifests written before it still read the same.
    expect(parsePerformance(valid(), "/stage/pack/x/performance.json").original_src).toBeNull();
    expect(parsePerformance({ ...valid(), original_url: null }, "/stage/pack/x/performance.json").original_src).toBeNull();
    expect(parsePerformance({ ...valid(), original_url: "original.mp3" }, "/stage/pack/x/performance.json").original_src).toBe("/stage/pack/x/original.mp3");
    const made = parsePerformance({ ...valid(), original_url: "original.mp3" }, "http://127.0.0.1:8100/v1/performances/abc/files/performance.json");
    expect(made.original_src).toBe("http://127.0.0.1:8100/v1/performances/abc/files/original.mp3");
    expect(() => parsePerformance({ ...valid(), original_url: "javascript:alert(1)" }, "/m.json")).toThrow(/not an http/);
    expect(() => parsePerformance({ ...valid(), original_url: 7 }, "/m.json")).toThrow(/original_url/);
  });

  it("takes a performance for a persona the code has never heard of", () => {
    // Contract 1.1: a persona id is any lower-case slug. Who is in the cast comes from the persona data.
    const p = parsePerformance({ ...valid(), persona_id: "guest-five" }, "/stage/samples/x/performance.json");
    expect(p.persona_id).toBe("guest-five");
    expect(performancesFor([p, parsePerformance(valid(), "/m.json")], "guest-five")).toEqual([p]);
  });

  it("carries a performance's warnings, and has none when the manifest has none", () => {
    expect(parsePerformance(valid(), "/m.json").warnings).toBeUndefined();
    const warned = parsePerformance({ ...valid(), origin: "local", provider: "local-dsp", warnings: ["The voice service was not used."] }, "/m.json");
    expect(warned.warnings).toEqual(["The voice service was not used."]);
  });

  it.each([
    ["schema", { schema: "anyspeed.performance/2" }, /schema/],
    ["persona id", { persona_id: "Not A Slug" }, /is not a persona id/],
    ["missing persona id", { persona_id: undefined }, /is not a persona id/],
    ["warnings", { warnings: "it fell back" }, /warnings must be a list/],
    ["warning", { warnings: ["fine", 5] }, /warnings must be a list/],
    ["maqam", { maqam_id: "major" }, /unknown maqam/],
    ["origin", { origin: "real" }, /unknown origin/],
    ["duration", { duration_s: 0 }, /duration_s/],
    ["audio link", { audio_url: 5 }, /audio_url/],
    ["a mock passed off as a conversion", { origin: "live" }, /does not fit provider/],
    ["a conversion passed off as local", { provider: "elevenlabs" }, /does not fit provider/],
  ])("refuses a bad %s", (_name, change, message) => {
    expect(() => parsePerformance({ ...valid(), ...change }, "/m.json")).toThrow(message);
  });

  it("checks viseme tracks", () => {
    const track = { schema: "anyspeed.visemes/1", duration_s: 2, cues: [{ t: 0, v: "sil", w: 0 }, { t: 0.5, v: "aa", w: 0.9 }] };
    expect(parseVisemeTrack(track).cues).toHaveLength(2);
    expect(() => parseVisemeTrack({ ...track, cues: [{ t: 0.1, v: "sil", w: 0 }] })).toThrow(/first cue/);
    expect(() => parseVisemeTrack({ ...track, cues: [{ t: 0, v: "sil", w: 0 }, { t: 0, v: "aa", w: 1 }] })).toThrow(/not later/);
    expect(() => parseVisemeTrack({ ...track, cues: [{ t: 0, v: "ah", w: 1 }] })).toThrow(/malformed/);
    expect(() => parseVisemeTrack({ ...track, cues: [{ t: 0, v: "aa", w: 1.5 }] })).toThrow(/weight/);
    expect(() => parseVisemeTrack({ ...track, cues: [{ t: 0, v: "sil", w: 0 }, { t: 2, v: "aa", w: 1 }] })).toThrow(/after the end/);
    expect(() => parseVisemeTrack({ ...track, cues: [] })).toThrow(/no cues/);
  });

  it("checks expression tracks", () => {
    const track = { schema: "anyspeed.expression/1", hop_s: 0.02, energy: [0, 0.5], pitch: [null, 0.1], onsets_s: [0.02] };
    expect(parseExpressionTrack(track).energy).toHaveLength(2);
    expect(() => parseExpressionTrack({ ...track, pitch: [null] })).toThrow(/differ in length/);
    expect(() => parseExpressionTrack({ ...track, hop_s: 0 })).toThrow(/hop_s/);
    expect(() => parseExpressionTrack({ ...track, energy: [0, "loud"] })).toThrow(/not a number/);
  });
});

describe("loading", () => {
  it("keeps the good performances when one manifest is broken", async () => {
    const files: Record<string, unknown> = {
      "/i.json": { schema: "anyspeed.performance-index/1", performances: ["a.json", "b.json", "c.json"] },
      "/a.json": valid(),
      "/b.json": { ...valid(), origin: "real" },
    };
    const get = async (url: string) => {
      if (!(url in files)) throw new ManifestError("HTTP 404", url);
      return files[url];
    };
    const loaded = await loadIndex("/i.json", get);
    expect(loaded.performances.map((p) => p.manifest_url)).toEqual(["/a.json"]);
    expect(loaded.failures.map((f) => f.url)).toEqual(["/b.json", "/c.json"]);
  });

  it("plays without expressions when only the expression track is broken", async () => {
    const p = parsePerformance(valid(), "/x/performance.json");
    const get = async (url: string) =>
      url.endsWith("visemes.json") ? { schema: "anyspeed.visemes/1", duration_s: 3, cues: [{ t: 0, v: "sil", w: 0 }] } : { schema: "nonsense" };
    const tracks = await loadTracks(p, get);
    expect(tracks.visemes.cues).toHaveLength(1);
    expect(tracks.expression).toBeNull();
  });
});

describe("the sample performances shipped with the site", () => {
  it("all load, are labelled as mock samples, and fit the preview length", async () => {
    const loaded = await loadIndex(SAMPLES_INDEX_URL, fromDisk);
    expect(loaded.failures).toEqual([]);
    expect(loaded.performances.length).toBeGreaterThanOrEqual(4);
    for (const id of PERSONA_IDS) expect(performancesFor(loaded.performances, id).length).toBeGreaterThan(0);
    for (const p of loaded.performances) {
      expect(p.origin).toBe("mock");
      expect(p.provider).toBe("mock");
      expect(p.source.kind).toBe("sample");
      expect(p.source.license).toBe("CC0-1.0");
      expect(p.source.track_id).toBeNull();
      expect(p.attribution).toBeNull();
      expect(p.duration_s).toBeLessThanOrEqual(MAX_PREVIEW_SECONDS);
      const tracks = await loadTracks(p, fromDisk);
      expect(Math.abs(tracks.visemes.duration_s - p.duration_s)).toBeLessThan(0.05);
      expect(tracks.expression).not.toBeNull();
      expect(Math.abs(tracks.expression!.energy.length * tracks.expression!.hop_s - p.duration_s)).toBeLessThan(0.1);
      expect(readFileSync(`${PUBLIC}${p.audio_src}`).byteLength).toBeGreaterThan(10_000);
    }
  });
});

describe("the demo pack", () => {
  it("accepts a path on this site or an https address, and nothing else", () => {
    expect(packIndexUrl("/stage/pack/index.json")).toBe("/stage/pack/index.json");
    expect(packIndexUrl(" https://store.example.com/stage/index.json ")).toBe("https://store.example.com/stage/index.json");
    expect(packIndexUrl(undefined)).toBeNull();
    expect(packIndexUrl("")).toBeNull();
    expect(packIndexUrl("//evil.example.com/index.json")).toBeNull();
    expect(packIndexUrl("http://store.example.com/index.json")).toBeNull();
    expect(packIndexUrl("javascript:alert(1)")).toBeNull();
  });

  const PACK = "https://store.example.com/stage/index.json";
  const packFiles: Record<string, unknown> = {
    [PACK]: { schema: "anyspeed.performance-index/1", performances: ["a/performance.json"] },
    "https://store.example.com/stage/a/performance.json": { ...valid(), id: "from-the-pack" },
  };
  const withPack = async (url: string): Promise<unknown> => (url in packFiles ? packFiles[url] : fromDisk(url));

  it("plays the pack when one is configured and usable", async () => {
    const stage = await loadStageIndex(PACK, withPack);
    expect(stage.source).toBe("pack");
    expect(stage.packProblem).toBeNull();
    expect(stage.performances.map((p) => p.id)).toEqual(["from-the-pack"]);
    expect(stage.performances[0].audio_src).toBe("https://store.example.com/stage/a/audio.mp3");
  });

  it("falls back to the shipped samples when the pack cannot be reached, and says why", async () => {
    const stage = await loadStageIndex(PACK, async (url) => {
      if (url.startsWith("https://")) throw new ManifestError("HTTP 503", url);
      return fromDisk(url);
    });
    expect(stage.source).toBe("samples");
    expect(stage.packProblem).toMatch(/could not be loaded: HTTP 503/);
    expect(stage.performances.length).toBeGreaterThan(0);
  });

  it("falls back when the pack lists nothing usable", async () => {
    const stage = await loadStageIndex(PACK, async (url) => (url === PACK ? { schema: "anyspeed.performance-index/1", performances: [] } : fromDisk(url)));
    expect(stage.source).toBe("samples");
    expect(stage.packProblem).toMatch(/no usable performance/);
  });

  it("plays the samples when no pack is configured", async () => {
    const stage = await loadStageIndex(null, fromDisk);
    expect(stage.source).toBe("samples");
    expect(stage.packProblem).toBeNull();
    expect(stage.failures).toEqual([]);
  });
});
