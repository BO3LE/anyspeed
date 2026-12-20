import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { parseExpressionTrack, parseVisemeTrack } from "@/lib/stage/manifest";
import { mouthAt, opennessOf } from "@/lib/stage/visemes";
import { HOP_S, loudnessTracks, rmsEnvelope, tracksFromWav } from "./lipsync";
import { encodeWavPcm16 } from "./wav";

const RATE = 16000;

/** A tone that is on during the given [from, to) spans, seconds. */
function tone(seconds: number, spans: [number, number][], amplitude = 0.5): Float32Array {
  const out = new Float32Array(Math.round(seconds * RATE));
  for (const [from, to] of spans) {
    for (let i = Math.round(from * RATE); i < Math.round(to * RATE); i += 1) out[i] = amplitude * Math.sin((2 * Math.PI * 220 * i) / RATE);
  }
  return out;
}
const openAt = (track: ReturnType<typeof loudnessTracks>["visemes"], t: number) => opennessOf(mouthAt(track, t));

describe("rmsEnvelope", () => {
  it("measures the level frame by frame", () => {
    const envelope = rmsEnvelope(tone(1, [[0.5, 1]]), RATE);
    expect(envelope.length).toBe(Math.round(1 / HOP_S));
    expect(envelope[10]).toBe(0);
    expect(envelope[75]).toBeCloseTo(0.5 / Math.SQRT2, 2);
  });
});

describe("loudnessTracks", () => {
  const spans: [number, number][] = [[0.5, 0.75], [1.1, 1.35], [1.7, 1.95], [2.3, 2.55]];
  const tracks = loudnessTracks(tone(3.5, spans), RATE);

  it("writes tracks the Stage accepts", () => {
    expect(() => parseVisemeTrack(tracks.visemes, "test")).not.toThrow();
    expect(() => parseExpressionTrack(tracks.expression, "test")).not.toThrow();
    expect(tracks.visemes.duration_s).toBe(3.5);
    expect(tracks.visemes.cues[0].t).toBe(0);
    for (let i = 1; i < tracks.visemes.cues.length; i += 1) expect(tracks.visemes.cues[i].t).toBeGreaterThan(tracks.visemes.cues[i - 1].t);
  });

  it("opens the mouth on each burst of sound and closes it between them", () => {
    for (const [from, to] of spans) expect(openAt(tracks.visemes, (from + to) / 2)).toBeGreaterThan(0.4);
    for (const quiet of [0.2, 0.93, 1.53, 2.13, 3.1]) expect(openAt(tracks.visemes, quiet)).toBeLessThan(0.05);
  });

  it("marks the start of each burst", () => {
    expect(tracks.expression.onsets_s.length).toBe(spans.length);
    tracks.expression.onsets_s.forEach((onset, i) => expect(Math.abs(onset - spans[i][0])).toBeLessThan(0.06));
    expect(Math.max(...tracks.expression.energy)).toBeGreaterThan(0.9);
    expect(tracks.expression.energy[5]).toBe(0);
  });

  it("keeps the mouth part open on a held sound, and closes when it ends", () => {
    const held = loudnessTracks(tone(4, [[0.5, 3]]), RATE);
    expect(openAt(held.visemes, 1.8)).toBeGreaterThan(0.25);
    expect(openAt(held.visemes, 3.3)).toBeLessThan(0.05);
  });

  it("does not depend on how loud the file is", () => {
    const quiet = loudnessTracks(tone(3.5, spans, 0.05), RATE);
    expect(quiet.visemes).toEqual(tracks.visemes);
  });

  it("stays closed on silence and on an empty file", () => {
    const silence = loudnessTracks(new Float32Array(RATE * 2), RATE);
    expect(silence.visemes.cues).toEqual([{ t: 0, v: "sil", w: 0 }]);
    expect(silence.expression.onsets_s).toEqual([]);
    expect(Math.max(...silence.expression.energy)).toBe(0);
    expect(loudnessTracks(new Float32Array(0), RATE).visemes.cues).toEqual([{ t: 0, v: "sil", w: 0 }]);
  });
});

describe("tracksFromWav", () => {
  it("reads the WAV the Speed Lab's player is given", () => {
    const tracks = tracksFromWav(encodeWavPcm16(tone(2, [[0.5, 0.8]]), RATE));
    expect(tracks).not.toBeNull();
    expect(openAt(tracks!.visemes, 0.65)).toBeGreaterThan(0.4);
  });

  it("returns null for anything else", () => {
    expect(tracksFromWav(new ArrayBuffer(10))).toBeNull();
    expect(tracksFromWav(new TextEncoder().encode("not a wav file, just some text that is long enough").buffer as ArrayBuffer)).toBeNull();
  });
});

describe("the singer card's audio path", () => {
  const web = join(__dirname, "..", "..", "..");
  const read = (path: string) => readFileSync(join(web, path), "utf8");

  it("does not use Web Audio", () => {
    for (const file of ["src/components/speed/SingingAvatarCard.tsx", "src/lib/audio/lipsync.ts", "src/components/stage/StageCanvas.tsx", "src/components/stage/StageExperience.tsx", "src/components/stage/PerformancePlayer.tsx"]) {
      const code = read(file).replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, ""); // comments may name what is avoided
      expect(code, file).not.toMatch(/AudioContext|createMediaElementSource|AnalyserNode|createAnalyser|wawa-lipsync/);
    }
  });

  it("no longer depends on the analyser package", () => {
    const manifest = JSON.parse(read("package.json")) as { dependencies: Record<string, string>; devDependencies?: Record<string, string> };
    expect(Object.keys({ ...manifest.dependencies, ...manifest.devDependencies })).not.toContain("wawa-lipsync");
  });
});
