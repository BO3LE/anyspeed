import { describe, expect, it } from "vitest";
import {
  CONTRACT_VERSION, PERSONA_IDS, PERSONA_ID_PATTERN, STUDIO_ERROR_CODES, TONIC_NOTES, isPersonaId,
  type BuiltInPersonaId, type Performance, type PersonaId, type StudioCredits, type StudioEstimateRequest, type StudioJob, type StudioPerformanceRequest,
} from "./contract";

/** A manifest exactly as contract 1.0 wrote it: no `warnings`. */
const v10: Performance = {
  schema: "anyspeed.performance/1", id: "perf_0123456789ab", persona_id: "nova", maqam_id: null,
  source: { kind: "sample", title: "Test vocal", artist: null, license: "CC0-1.0", license_url: null, track_id: null, start_s: 0, duration_s: 15 },
  audio_url: "audio.wav", audio_mime: "audio/wav", duration_s: 15, visemes_url: "visemes.json", expression_url: null, pitch_url: null,
  origin: "mock", provider: "mock", credits_estimated: 0, credits_charged: 0, attribution: null, created_at: "2026-12-19T00:00:00Z",
};

describe("stage contract 1.1 and 1.2 (additions only)", () => {
  it("keeps the four built-in personas and accepts a new one by its folder name", () => {
    expect(CONTRACT_VERSION).toBe("1.3");
    expect([...PERSONA_IDS]).toEqual(["rashed", "layan", "zayn", "nova"]);
    const builtIn: BuiltInPersonaId = "rashed";
    const fifth: PersonaId = "mariam";                       // compiles: an id is no longer a closed list
    const byId: Record<BuiltInPersonaId, number> = { rashed: 1, layan: 2, zayn: 3, nova: 4 };
    expect(byId[builtIn]).toBe(1);
    for (const good of [...PERSONA_IDS, fifth, "dj-noor", "singer2", "ab"]) expect(isPersonaId(good)).toBe(true);
    for (const bad of ["", "a", "Rashed", "rashed ", "2pac", "-noor", "noor_1", "../nova", "nova/..", "n".repeat(33), null, 7]) {
      expect(isPersonaId(bad)).toBe(false);
    }
    expect(PERSONA_ID_PATTERN.source).toBe("^[a-z][a-z0-9-]{1,31}$");   // the Python mirror uses the same pattern
  });

  it("reads a 1.0 manifest unchanged and a 1.1 manifest with warnings", () => {
    expect(v10.warnings).toBeUndefined();
    const noted: Performance = { ...v10, persona_id: "mariam", warnings: ["The maqam step was skipped: the engine is not installed."] };
    expect(noted.warnings).toHaveLength(1);
  });

  it("lists the service's error codes, the 1.0 ones first and in their order", () => {
    expect(STUDIO_ERROR_CODES).toHaveLength(12);
    expect(new Set(STUDIO_ERROR_CODES).size).toBe(12);
    expect(STUDIO_ERROR_CODES.slice(0, 11)).toEqual([
      "bad_request", "not_found", "unknown_persona", "unknown_maqam", "too_long", "license_forbids_changes", "live_disabled",
      "budget_exceeded", "provider_unavailable", "copyrighted_material", "upload_too_large",
    ]);
    expect(STUDIO_ERROR_CODES[11]).toBe("internal_error");
  });

  it("keeps every 1.0 request and response shape valid", () => {
    const estimate10: StudioEstimateRequest = { persona_id: "rashed", duration_s: 15 };
    const estimate11: StudioEstimateRequest = { ...estimate10, source: { kind: "sample" }, start_s: 0, seed: 0, allow_live: false, allow_long: false };
    const job10: StudioJob = { id: "x", status: "done", stage: null, performance: v10, error: null };
    const job11: StudioJob = { ...job10, warnings: ["ElevenLabs was not used (live_disabled); the local voice was used instead."] };
    const credits10: StudioCredits = {
      provider: "elevenlabs", live: false, source: "ledger", tier: null, limit: null, used: null, remaining: null, resets_at: null,
      ledger: { month_cap: 8500, month_spent: 0, live_reserve: 1800 },
    };
    const credits11: StudioCredits = { ...credits10, ledger: { ...credits10.ledger, presentation: false } };
    expect(estimate11.source?.kind).toBe("sample");
    expect(job10.warnings).toBeUndefined();
    expect(job11.warnings).toHaveLength(1);
    expect(credits11.ledger.presentation).toBe(false);
  });
});

describe("stage contract 1.3 (additions only)", () => {
  it("names a tonic by one of twelve notes, the same list as the Python mirror", () => {
    expect([...TONIC_NOTES]).toEqual(["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]);
    const byHz: StudioPerformanceRequest = { persona_id: "nova", source: { kind: "sample" }, maqam_id: "rast", tonic_hz: 146.83 };
    const byNote: StudioPerformanceRequest = { persona_id: "nova", source: { kind: "sample" }, maqam_id: "rast", tonic_note: "D" };
    expect(byHz.tonic_note).toBeUndefined();
    expect(byNote.tonic_note).toBe("D");
  });
});
