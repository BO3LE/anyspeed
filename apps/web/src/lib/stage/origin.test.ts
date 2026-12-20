import { describe, expect, it } from "vitest";
import { ELEVENLABS_ATTRIBUTION, ORIGINS } from "./contract";
import { describeOrigin, safeLink, warningsOf } from "./origin";

describe("the origin of a performance", () => {
  it("has a label and a sentence for every origin", () => {
    for (const origin of ORIGINS) {
      const note = describeOrigin({ origin, provider: origin === "live" || origin === "cached" ? "elevenlabs" : origin === "local" ? "local-dsp" : "mock", attribution: null });
      expect(note.label).toBe({ live: "ElevenLabs (live)", cached: "ElevenLabs (cached)", local: "Local DSP", mock: "MOCK (synthetic)" }[origin]);
      expect(note.text.length).toBeGreaterThan(10);
    }
  });

  it("never lets a local or mock performance pass as a voice conversion", () => {
    for (const origin of ["local", "mock"] as const) {
      const note = describeOrigin({ origin, provider: origin === "local" ? "local-dsp" : "mock", attribution: null });
      expect(note.converted).toBe(false);
      expect(note.text).toMatch(/not a voice conversion/);
      expect(note.attribution).toBeNull();
    }
  });

  it("never labels a non-ElevenLabs provider as ElevenLabs, and a mock origin stays MOCK", () => {
    const wrong = describeOrigin({ origin: "live", provider: "local-dsp", attribution: null });
    expect(wrong.label).toBe("Local DSP");
    expect(wrong.converted).toBe(false);
    expect(describeOrigin({ origin: "cached", provider: "mock", attribution: null }).label).toBe("MOCK (synthetic)");
    expect(describeOrigin({ origin: "mock", provider: "elevenlabs", attribution: null }).label).toBe("MOCK (synthetic)");
  });

  it("credits ElevenLabs on everything it converted, whether or not the manifest remembered to", () => {
    expect(describeOrigin({ origin: "cached", provider: "elevenlabs", attribution: null }).attribution).toBe(ELEVENLABS_ATTRIBUTION);
    expect(describeOrigin({ origin: "live", provider: "elevenlabs", attribution: "something else" }).attribution).toBe(ELEVENLABS_ATTRIBUTION);
  });
});

describe("provenance.label", () => {
  const base = { origin: "local" as const, provider: "local-dsp" as const, attribution: null };
  it("is preferred when present", () => {
    expect(describeOrigin({ ...base, origin: "cached", provider: "elevenlabs", provenance: { label: "elevenlabs-live" } }).label).toBe("ElevenLabs (live)");
    expect(describeOrigin({ ...base, provenance: { label: "local-dsp" } }).label).toBe("Local DSP");
    expect(describeOrigin({ ...base, origin: "live", provider: "elevenlabs", provenance: { label: "mock" } }).label).toBe("MOCK (synthetic)");
  });
  it("falls back to the origin when absent, null or unknown", () => {
    expect(describeOrigin(base).label).toBe("Local DSP");
    expect(describeOrigin({ ...base, provenance: null }).label).toBe("Local DSP");
    expect(describeOrigin({ ...base, provenance: { label: "elevenlabs-live" as never, simulated: false } }).label).toBe("Local DSP");
    expect(describeOrigin({ ...base, provenance: { label: "bogus" as never } }).label).toBe("Local DSP");
  });
  it("shows a simulated result as MOCK, never ElevenLabs", () => {
    const note = describeOrigin({ origin: "live", provider: "elevenlabs", attribution: null, provenance: { label: "elevenlabs-live", simulated: true } });
    expect(note.label).toBe("MOCK (synthetic)");
    expect(note.converted).toBe(false);
    expect(note.attribution).toBeNull();
  });
  it("never claims ElevenLabs when the provider is not ElevenLabs", () => {
    const note = describeOrigin({ ...base, provenance: { label: "elevenlabs-cached" } });
    expect(note.label).toBe("Local DSP");
    expect(note.converted).toBe(false);
  });
});

describe("the warnings of a performance", () => {
  it("are empty when the manifest has none, so nothing is shown", () => {
    expect(warningsOf({})).toEqual([]);
    expect(warningsOf({ warnings: undefined })).toEqual([]);
    expect(warningsOf({ warnings: [] })).toEqual([]);
    expect(warningsOf({ warnings: ["", "   "] })).toEqual([]);
  });

  it("are shown as written, trimmed, once each", () => {
    expect(warningsOf({ warnings: ["  The voice service was not used; a local voice was made instead. ", "Pitch correction was skipped.", "Pitch correction was skipped."] })).toEqual([
      "The voice service was not used; a local voice was made instead.",
      "Pitch correction was skipped.",
    ]);
  });

  it("survive a manifest that was not checked", () => {
    expect(warningsOf({ warnings: "one sentence" as unknown as string[] })).toEqual([]);
    expect(warningsOf({ warnings: ["kept", 5 as unknown as string, null as unknown as string] })).toEqual(["kept"]);
  });
});

describe("licence links", () => {
  it("are shown only for ordinary web addresses", () => {
    expect(safeLink("https://creativecommons.org/publicdomain/zero/1.0/")).toBe("https://creativecommons.org/publicdomain/zero/1.0/");
    expect(safeLink("javascript:alert(1)")).toBeNull();
    expect(safeLink("not a link")).toBeNull();
    expect(safeLink(null)).toBeNull();
  });
});
