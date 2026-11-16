import { describe, expect, it } from "vitest";
import type { HistoryItem } from "./api/types";
import { mergeHistory } from "./history";

function run(id: string, at: string): HistoryItem {
  const engine = { matched: false, track_id: null, title: null, artist: null, score: 0, speed: null, latency_ms: 1 };
  return { id, created_at: at, source: "mic", duration_s: 10, truth: null, classic: engine, peaknet: engine };
}

describe("mergeHistory", () => {
  it("merges local and server runs without duplicates, newest first", () => {
    const local = [run("b", "2026-01-02T00:00:00Z"), run("a", "2026-01-01T00:00:00Z")];
    const server = [run("c", "2026-01-03T00:00:00Z"), run("a", "2026-01-01T00:00:00Z")];
    expect(mergeHistory(local, server).map((r) => r.id)).toEqual(["c", "b", "a"]);
  });

  it("returns local runs alone when the server has none", () => {
    expect(mergeHistory([run("a", "2026-01-01T00:00:00Z")], []).map((r) => r.id)).toEqual(["a"]);
  });
});
