import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import type { VisemeTrack } from "./contract";
import { parseVisemeTrack } from "./manifest";
import { measureTiming, openDuringSilence, summarise, type TimingEvent, type TruthSegment } from "./timing";

const REPO = fileURLToPath(new URL("../../../../..", import.meta.url));
const PUBLIC = fileURLToPath(new URL("../../../public", import.meta.url));
const TRUTH = `${REPO}/packages/visemes/samples/truth`;

const truth: TruthSegment[] = [
  { start_s: 0, end_s: 0.5, phoneme: "-", viseme: "sil" },
  { start_s: 0.5, end_s: 1.5, phoneme: "a", viseme: "aa" },
  { start_s: 1.5, end_s: 2.0, phoneme: "-", viseme: "sil" },
];
const track = (open: number, close: number): VisemeTrack => ({
  schema: "anyspeed.visemes/1",
  duration_s: 2,
  cues: [{ t: 0, v: "sil", w: 0 }, { t: open, v: "aa", w: 1 }, { t: close, v: "sil", w: 0 }],
});

describe("measureTiming", () => {
  it("reports a mouth that opens half-way exactly on the vowel as on time", () => {
    const events = measureTiming(track(0.5, 1.5), truth, { lead: 0 });
    expect(events.map((e) => e.kind)).toEqual(["open", "close"]);
    expect(Math.abs(events[0].delay_s)).toBeLessThan(0.002);
    expect(events[1].delay_s).toBeGreaterThan(0);
    expect(events[1].delay_s).toBeLessThan(0.045);
  });

  it("reports late and early cues by the amount they are off", () => {
    const late = measureTiming(track(0.6, 1.6), truth, { lead: 0 });
    expect(late[0].delay_s).toBeCloseTo(0.1, 2);
    const early = measureTiming(track(0.42, 1.42), truth, { lead: 0 });
    expect(early[0].delay_s).toBeCloseTo(-0.08, 2);
    expect(early[1].delay_s).toBeLessThan(0);
  });

  it("does not call a mouth early for opening on the consonant that leads into the vowel", () => {
    const sung: TruthSegment[] = [
      { start_s: 0, end_s: 0.4, phoneme: "-", viseme: "sil" },
      { start_s: 0.4, end_s: 0.5, phoneme: "l", viseme: "nn" },
      { start_s: 0.5, end_s: 1.5, phoneme: "a", viseme: "aa" },
      { start_s: 1.5, end_s: 2.0, phoneme: "-", viseme: "sil" },
    ];
    const withConsonant = measureTiming(track(0.4, 1.5), sung, { lead: 0 });
    expect(withConsonant[0].delay_s).toBeCloseTo(-0.1, 2);
    expect(withConsonant[0].early_s).toBeLessThan(0.002);
    expect(withConsonant[0].ok).toBe(true);
    const beforeAnySound = measureTiming(track(0.25, 1.5), sung, { lead: 0 });
    expect(beforeAnySound[0].early_s).toBeCloseTo(0.15, 2);
    expect(beforeAnySound[0].ok).toBe(false);
  });

  it("counts a mouth that never opens, or opens far too late, as a miss", () => {
    const shut: VisemeTrack = { schema: "anyspeed.visemes/1", duration_s: 2, cues: [{ t: 0, v: "sil", w: 0 }] };
    const events = measureTiming(shut, truth);
    expect(events.map((e) => [e.kind, e.ok])).toEqual([["open", false], ["close", false]]);
    const late = measureTiming(track(0.7, 1.5), truth, { lead: 0 });
    expect(late[0].ok).toBe(false);
    expect(summarise(late, "open").ok).toBe(0);
  });

  it("measures how much of the silence the mouth spends open", () => {
    expect(openDuringSilence(track(0.5, 1.5), truth, { lead: 0 })).toBe(0);
    expect(openDuringSilence(track(0.2, 1.5), truth, { lead: 0 })).toBeGreaterThan(0.3);
  });

  it("sets aside a vowel sung on from another, where the mouth is already open", () => {
    const legato: TruthSegment[] = [truth[0], { start_s: 0.5, end_s: 1.0, phoneme: "a", viseme: "aa" }, { start_s: 1.0, end_s: 1.5, phoneme: "a", viseme: "aa" }, truth[2]];
    const events = measureTiming(track(0.5, 1.5), legato, { lead: 0 });
    expect(events.map((e) => [e.kind, e.held ?? false])).toEqual([["open", false], ["open", true], ["close", false]]);
    expect(summarise(events, "open")).toMatchObject({ count: 1, held: 1, ok: 1 });
  });

  it("summarises", () => {
    const event = (delay_s: number, early_s = 0): TimingEvent => ({ kind: "open", at_s: 1, delay_s, early_s, ok: delay_s <= 0.08 && early_s <= 0.08 });
    const events: TimingEvent[] = [event(0.01), event(-0.03), event(0.09), event(-0.2, 0.15), { ...event(0.02), kind: "close" }];
    expect(summarise([...events, { ...event(-0.3), held: true }], "open")).toEqual({ count: 4, held: 1, ok: 2, median_ms: 10, latest_ms: 90, earliest_ms: -200, worst_early_ms: 150 });
    expect(summarise(events, "close").count).toBe(1);
  });
});

// The synthesiser that made the samples knows what was sung and when. With the repository's truth files at
// hand, time the mouth the Stage draws against them. `npm test -- timing` prints the figures docs/AVATARS.md quotes.
describe.runIf(existsSync(TRUTH))("mouth timing on the shipped samples", () => {
  const index = JSON.parse(readFileSync(`${PUBLIC}/stage/samples/index.json`, "utf8")) as { performances: string[] };
  const ids = index.performances.map((p) => p.replace(/\/performance\.json$/, ""));
  const all: TimingEvent[] = [];
  const rows: Record<string, unknown> = {};
  let silence = 0;

  it.each(ids)("%s: shut within 80 ms of a silence, open within 80 ms of a sustained vowel, shut in between", (id) => {
    const visemes = parseVisemeTrack(JSON.parse(readFileSync(`${PUBLIC}/stage/samples/${id}/visemes.json`, "utf8")));
    const segments = (JSON.parse(readFileSync(`${TRUTH}/${id}.json`, "utf8")) as { segments: TruthSegment[] }).segments;
    const events = measureTiming(visemes, segments);
    const openInSilence = openDuringSilence(visemes, segments);
    all.push(...events);
    silence = Math.max(silence, openInSilence);
    rows[id] = { open: summarise(events, "open"), close: summarise(events, "close"), open_share_of_silence: openInSilence };
    expect(events.length).toBeGreaterThan(0);
    for (const event of events) expect(event.ok, `${event.kind} at ${event.at_s} s: delay ${event.delay_s} s, early ${event.early_s} s`).toBe(true);
    expect(openInSilence).toBe(0);
  });

  it("prints the measurement", () => {
    console.log(`MOUTH_TIMING ${JSON.stringify({ all: { open: summarise(all, "open"), close: summarise(all, "close"), worst_open_share_of_silence: silence }, samples: rows })}`);
    expect(all.length).toBeGreaterThan(20);
  });
});
