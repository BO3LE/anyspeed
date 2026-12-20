import { describe, expect, it } from "vitest";
import type { StudioCredits, StudioJob } from "./contract";
import {
  STUDIO_STAGES,
  StudioRequestError,
  StudioUnreachableError,
  buildRequest,
  creditMeter,
  estimateFor,
  explainStudioError,
  followJob,
  performanceOfJob,
  stageLabel,
  studioAddress,
  studioClient,
  withLocalVoice,
  type Fetcher,
  type StudioForm,
  costQuestion,
  sentence,
} from "./studio";

const BASE = "http://127.0.0.1:8100";

const reply = (status: number, body: unknown): Response => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

/** A stand-in for fetch that answers from a table and remembers what it was asked. */
function fake(table: Record<string, (init?: RequestInit) => Response>) {
  const asked: { url: string; init?: RequestInit }[] = [];
  const fetcher: Fetcher = async (url, init) => {
    asked.push({ url, init });
    const answer = table[`${init?.method ?? "GET"} ${url.slice(BASE.length)}`];
    if (!answer) throw new TypeError("Failed to fetch");
    return answer(init);
  };
  return { fetcher, asked };
}

const performance = (over: Record<string, unknown> = {}) => ({
  schema: "anyspeed.performance/1", id: "abc", persona_id: "layan", maqam_id: "bayati",
  source: { kind: "library", title: "Street Music", artist: "AWOL", license: "CC BY-NC-SA 3.0", license_url: "https://creativecommons.org/licenses/by-nc-sa/3.0/", track_id: "000134", start_s: 20, duration_s: 10 },
  audio_url: "audio.mp3", audio_mime: "audio/mpeg", duration_s: 10, visemes_url: "visemes.json", expression_url: "expression.json", pitch_url: "pitch.json",
  origin: "local", provider: "local-dsp", credits_estimated: 0, credits_charged: 0, attribution: null, created_at: "2026-12-20T09:00:00Z",
  ...over,
});

const job = (over: Partial<StudioJob> = {}): StudioJob => ({ id: "abc", status: "running", stage: "separate", performance: null, error: null, ...over });

describe("studioAddress", () => {
  it("accepts an address on this computer and reduces it to its origin", () => {
    expect(studioAddress("http://127.0.0.1:8100")).toBe("http://127.0.0.1:8100");
    expect(studioAddress(" http://localhost:8100/v1/ ")).toBe("http://localhost:8100");
    expect(studioAddress("http://[::1]:8100")).toBe("http://[::1]:8100");
  });
  it("is null when nothing is configured", () => {
    expect(studioAddress(undefined)).toBeNull();
    expect(studioAddress("")).toBeNull();
    expect(studioAddress("   ")).toBeNull();
  });
  it("refuses anything that is not this computer: the Studio is never deployed", () => {
    expect(studioAddress("https://studio.example.com")).toBeNull();
    expect(studioAddress("http://192.168.1.20:8100")).toBeNull();
    expect(studioAddress("http://127.0.0.1.example.com:8100")).toBeNull();
    expect(studioAddress("https://127.0.0.1:8100")).toBeNull();
    expect(studioAddress("not a url")).toBeNull();
  });
});

describe("studioClient", () => {
  it("reads health, credits, maqamat and personas", async () => {
    const { fetcher } = fake({
      "GET /health": () => reply(200, { ok: true, live: false }),
      "GET /v1/credits": () => reply(200, { provider: "elevenlabs", source: "ledger" }),
      "GET /v1/maqamat": () => reply(200, { maqamat: [{ id: "hijaz" }] }),
      "GET /v1/personas": () => reply(200, { personas: [{ persona: { id: "rashed" }, voices: {}, avatar: null }] }),
    });
    const client = studioClient(BASE, fetcher);
    expect((await client.health()).ok).toBe(true);
    expect((await client.credits()).source).toBe("ledger");
    expect((await client.maqamat()).map((m) => m.id)).toEqual(["hijaz"]);
    expect((await client.personas())[0].persona.id).toBe("rashed");
  });

  it("posts a performance request as JSON and never adds allow_live on its own", async () => {
    const { fetcher, asked } = fake({ "POST /v1/performances": () => reply(202, job({ status: "queued", stage: null })) });
    const made = await studioClient(BASE, fetcher).create({ persona_id: "layan", maqam_id: "bayati", source: { kind: "sample" }, duration_s: 10 });
    expect(made.status).toBe("queued");
    expect(asked[0].url).toBe(`${BASE}/v1/performances`);
    const sent = JSON.parse(String(asked[0].init?.body));
    expect(sent).toEqual({ persona_id: "layan", maqam_id: "bayati", source: { kind: "sample" }, duration_s: 10 });
    expect("allow_live" in sent).toBe(false);
  });

  it("hands over a recording as a form with the licence statement", async () => {
    const { fetcher, asked } = fake({ "POST /v1/uploads": () => reply(200, { upload_id: "u1", duration_s: 8.5 }) });
    const result = await studioClient(BASE, fetcher).upload(new Blob(["RIFF"]), "Our own recording", "take one.wav");
    expect(result).toEqual({ upload_id: "u1", duration_s: 8.5 });
    const form = asked[0].init?.body as FormData;
    expect(form.get("license")).toBe("Our own recording");
    expect((form.get("file") as File).name).toBe("take one.wav");
  });

  it("turns the Studio's own error into a StudioRequestError with its code", async () => {
    const { fetcher } = fake({ "POST /v1/performances": () => reply(402, { error: { code: "budget_exceeded", message: "The monthly cap is reached." } }) });
    const failure = await studioClient(BASE, fetcher).create({ persona_id: "layan", source: { kind: "sample" } }).catch((e) => e);
    expect(failure).toBeInstanceOf(StudioRequestError);
    expect(failure).toMatchObject({ code: "budget_exceeded", status: 402, message: "The monthly cap is reached." });
  });

  it("reports an answer without an error body as an internal error with the status", async () => {
    const { fetcher } = fake({ "GET /health": () => new Response("<html>", { status: 502 }) });
    await expect(studioClient(BASE, fetcher).health()).rejects.toMatchObject({ code: "internal_error", status: 502 });
  });

  it("says the Studio is unreachable when nothing answers", async () => {
    const failure = await studioClient(BASE, fake({}).fetcher).health().catch((e) => e);
    expect(failure).toBeInstanceOf(StudioUnreachableError);
    expect(failure.base).toBe(BASE);
  });

  it("builds the manifest address of a finished performance", () => {
    expect(studioClient(BASE, fake({}).fetcher).manifestUrl("a b")).toBe(`${BASE}/v1/performances/a%20b/files/performance.json`);
  });
});

describe("followJob", () => {
  it("asks until the job is done and reports each state", async () => {
    const states = [job({ stage: "voice" }), job({ stage: "maqam" }), job({ status: "done", stage: null, performance: performance() as never })];
    const seen: (string | null)[] = [];
    const slept: number[] = [];
    const done = await followJob({ job: async () => states.shift()! }, job({ status: "queued", stage: null }), {
      onUpdate: (j) => seen.push(j.stage),
      sleep: async (ms) => void slept.push(ms),
      intervalMs: 10,
    });
    expect(done.status).toBe("done");
    expect(seen).toEqual([null, "voice", "maqam", null]);
    expect(slept).toEqual([10, 10, 10]);
  });

  it("returns at once when the job is already finished", async () => {
    const finished = job({ status: "failed", stage: null, error: { code: "provider_unavailable", message: "x" } });
    const result = await followJob({ job: async () => { throw new Error("must not be asked"); } }, finished, { sleep: async () => {} });
    expect(result).toBe(finished);
  });

  it("gives up after the timeout", async () => {
    let clock = 0;
    const waiting = followJob({ job: async () => job() }, job(), { sleep: async (ms) => void (clock += ms), now: () => clock, intervalMs: 100, timeoutMs: 250 });
    await expect(waiting).rejects.toMatchObject({ code: "internal_error", status: 504 });
  });

  it("stops when cancelled", async () => {
    const controller = new AbortController();
    const waiting = followJob({ job: async () => job() }, job(), { sleep: async () => controller.abort(), signal: controller.signal });
    await expect(waiting).rejects.toMatchObject({ name: "AbortError" });
  });
});

describe("performanceOfJob", () => {
  const client = studioClient(BASE, fake({}).fetcher);

  it("resolves the audio and tracks next to the Studio's manifest", () => {
    const show = performanceOfJob(client, job({ status: "done", stage: null, performance: performance() as never }));
    expect(show.manifest_url).toBe(`${BASE}/v1/performances/abc/files/performance.json`);
    expect(show.audio_src).toBe(`${BASE}/v1/performances/abc/files/audio.mp3`);
    expect(show.visemes_src).toBe(`${BASE}/v1/performances/abc/files/visemes.json`);
    expect(show.origin).toBe("local");
  });

  it("throws the job's own error when it failed", () => {
    const failed = job({ status: "failed", stage: "voice", error: { code: "copyrighted_material", message: "Refused." } });
    expect(() => performanceOfJob(client, failed)).toThrowError(expect.objectContaining({ code: "copyrighted_material", message: "Refused." }));
  });

  it("throws when a finished job has no performance, or one that breaks the contract", () => {
    expect(() => performanceOfJob(client, job({ status: "done", stage: null }))).toThrow(StudioRequestError);
    // A local result that claims to be a live conversion must never reach the Stage.
    const lying = job({ status: "done", stage: null, performance: performance({ origin: "live", provider: "local-dsp" }) as never });
    expect(() => performanceOfJob(client, lying)).toThrow();
  });
});

describe("explainStudioError", () => {
  it("offers the local voice for a busy service, a spent budget, a switched-off service and a refused upload", () => {
    for (const code of ["provider_unavailable", "budget_exceeded", "live_disabled", "copyrighted_material"]) {
      const problem = explainStudioError(new StudioRequestError(code, "Detail.", 400));
      expect(problem.localVoiceHelps, code).toBe(true);
      expect(problem.text, code).toContain("Detail.");
    }
    expect(explainStudioError(new StudioRequestError("provider_unavailable", "x", 503)).text).toMatch(/try again/i);
    expect(explainStudioError(new StudioRequestError("budget_exceeded", "x", 402)).title).toBe("The credits are the limit");
  });

  it("does not offer the local voice where it would not help", () => {
    for (const code of ["license_forbids_changes", "too_long", "upload_too_large", "bad_request", "unknown_maqam", "internal_error", "something_new"]) {
      expect(explainStudioError(new StudioRequestError(code, "Detail.", 400)).localVoiceHelps, code).toBe(false);
    }
  });

  it("says how to start the Studio when it is not running, and copes with anything else", () => {
    const down = explainStudioError(new StudioUnreachableError(BASE));
    expect(down.title).toBe("The Studio is not running");
    expect(down.text).toContain(BASE);
    expect(explainStudioError(new Error("boom")).text).toBe("boom");
    expect(explainStudioError("plain").text).toBe("plain");
  });
});

describe("creditMeter", () => {
  const credits = (over: Partial<StudioCredits> = {}): StudioCredits => ({
    provider: "elevenlabs", live: false, source: "ledger", tier: null, limit: null, used: null, remaining: null, resets_at: null,
    ledger: { month_cap: 8500, month_spent: 0, live_reserve: 1800, presentation: false },
    ...over,
  });

  it("shows the Studio's own record when the account was not read", () => {
    const meter = creditMeter(credits());
    expect(meter).toMatchObject({ cap: 8500, spent: 0, spentShare: 0, reserve: 1800, reserveOpen: false, live: false, accountRemaining: null });
    expect(meter.source).toMatch(/own record/);
  });

  it("shows the account's numbers when they were read, and the open reserve in presentation mode", () => {
    const meter = creditMeter(credits({ live: true, source: "account", tier: "free", limit: 10000, used: 2125, remaining: 7875, ledger: { month_cap: 8500, month_spent: 2125, live_reserve: 1800, presentation: true } }));
    expect(meter).toMatchObject({ accountRemaining: 7875, accountLimit: 10000, spent: 2125, spentShare: 0.25, reserveOpen: true, live: true });
    expect(meter.source).toMatch(/ElevenLabs account/);
  });

  it("never reports more than the whole cap as spent, and labels invented numbers", () => {
    expect(creditMeter(credits({ ledger: { month_cap: 100, month_spent: 250, live_reserve: 0 } })).spentShare).toBe(1);
    expect(creditMeter(credits({ ledger: { month_cap: 0, month_spent: 0, live_reserve: 0 } })).spentShare).toBe(0);
    expect(creditMeter(credits({ source: "mock" })).source).toMatch(/not a real account/);
  });
});

describe("stage labels", () => {
  it("names every stage of the pipeline in order", () => {
    expect(STUDIO_STAGES.map((s) => s.id)).toEqual(["separate", "voice", "pitch", "maqam", "mix", "visemes"]);
    expect(stageLabel("maqam")).toBe("Applying the maqam");
    expect(stageLabel(null)).toBe("Working");
    expect(stageLabel("cut")).toBe("Working");
  });
});

describe("buildRequest", () => {
  const form = (over: Partial<StudioForm> = {}): StudioForm => ({
    personaId: "layan", kind: "library", trackId: "000134", uploadId: null, startS: "20", durationS: "12", maqamId: "bayati", tonicHz: "", voice: "auto", spend: false, ...over,
  });
  const requestOf = (over: Partial<StudioForm> = {}) => {
    const built = buildRequest(form(over));
    if ("problem" in built) throw new Error(built.problem);
    return built.request;
  };
  const problemOf = (over: Partial<StudioForm>) => {
    const built = buildRequest(form(over));
    return "problem" in built ? built.problem : null;
  };

  it("builds a library request that cannot spend anything", () => {
    const request = requestOf();
    expect(request).toEqual({ persona_id: "layan", maqam_id: "bayati", source: { kind: "library", track_id: "000134" }, start_s: 20, duration_s: 12 });
    expect("allow_live" in request).toBe(false);
    expect("provider" in request).toBe(false);
  });

  it("sets allow_live only when the presenter ticked the box, and never together with the local voice", () => {
    expect(requestOf({ spend: true }).allow_live).toBe(true);
    const local = requestOf({ spend: true, voice: "local" });
    expect(local.provider).toBe("local-dsp");
    expect("allow_live" in local).toBe(false);
  });

  it("sends the tonic only with a maqam and only when one was typed", () => {
    expect(requestOf({ tonicHz: "220" }).tonic_hz).toBe(220);
    expect(requestOf({ tonicHz: " 196,5 " }).tonic_hz).toBe(196.5);
    expect("tonic_hz" in requestOf({ tonicHz: "" })).toBe(false);
    expect("tonic_hz" in requestOf({ maqamId: null, tonicHz: "220" })).toBe(false);
    expect(requestOf({ maqamId: null }).maqam_id).toBeNull();
  });

  it("asks for the built-in sample from its beginning", () => {
    expect(requestOf({ kind: "sample", trackId: null, startS: "45" })).toMatchObject({ source: { kind: "sample" }, start_s: 0 });
  });

  it("names the recording by its upload", () => {
    expect(requestOf({ kind: "recording", uploadId: "u1", startS: "" })).toMatchObject({ source: { kind: "recording", upload_id: "u1" }, start_s: 0 });
  });

  it("says what is wrong instead of sending a request the Studio would refuse", () => {
    expect(problemOf({ durationS: "20" })).toMatch(/between 3 and 15 seconds/);
    expect(problemOf({ durationS: "" })).toMatch(/between 3 and 15 seconds/);
    expect(problemOf({ durationS: "abc" })).toMatch(/between 3 and 15 seconds/);
    expect(problemOf({ startS: "-1" })).toMatch(/start/);
    expect(problemOf({ trackId: null })).toMatch(/Pick a song/);
    expect(problemOf({ kind: "recording", uploadId: null })).toMatch(/recording/);
    expect(problemOf({ tonicHz: "5" })).toMatch(/between 20 and 2000 Hz/);
    expect(problemOf({ tonicHz: "la" })).toMatch(/between 20 and 2000 Hz/);
    expect(problemOf({ personaId: "Not An Id" })).toMatch(/persona/);
  });
});

describe("withLocalVoice and estimateFor", () => {
  it("drops allow_live when falling back to the local voice", () => {
    const local = withLocalVoice({ persona_id: "nova", source: { kind: "sample" }, duration_s: 10, allow_live: true, tonic_hz: 220, maqam_id: "rast" });
    expect(local).toEqual({ persona_id: "nova", source: { kind: "sample" }, duration_s: 10, tonic_hz: 220, maqam_id: "rast", provider: "local-dsp" });
  });
  it("asks what the request would cost if agreed, for the same excerpt", () => {
    expect(estimateFor({ persona_id: "nova", source: { kind: "library", track_id: "000134" }, start_s: 20, duration_s: 10 })).toEqual({
      persona_id: "nova", duration_s: 10, provider: "auto", source: { kind: "library", track_id: "000134" }, start_s: 20, allow_live: true,
    });
  });
});

describe("the cost question", () => {
  const base = { provider: "elevenlabs" as const, credits: 300, cached: false, allowed: true, reason: null };

  it("names the credits and asks to spend them", () => {
    expect(costQuestion(base, (n) => `${n}!`)).toEqual({ text: "The Studio estimates 300! credits for this conversion.", proceed: "Spend about 300! credits", spends: true });
  });

  it("goes by the credits, not by what the provider is called", () => {
    // A Studio pointed at a test server reports its provider as "mock"; credits would still be counted.
    const question = costQuestion({ ...base, provider: "mock", credits: 138 });
    expect(question.spends).toBe(true);
    expect(question.proceed).toBe("Spend about 138 credits");
  });

  it("says a cached conversion costs nothing", () => {
    expect(costQuestion({ ...base, cached: true })).toEqual({ text: "This voice conversion is already in the cache. It costs nothing.", proceed: "Make it", spends: false });
  });

  it("passes on why ElevenLabs would not be used, once", () => {
    const question = costQuestion({ provider: "local-dsp", credits: 0, cached: false, allowed: true, reason: "ElevenLabs would not be used (provider_unavailable): it could not be reached" });
    expect(question.text).toBe("ElevenLabs would not be used (provider_unavailable): it could not be reached. Nothing would be spent.");
    expect(question.spends).toBe(false);
    expect(costQuestion({ provider: "local-dsp", credits: 0, cached: false, allowed: true, reason: null }).text).toMatch(/^ElevenLabs would not be used.*Nothing would be spent\.$/);
  });

  it("offers no way ahead when the Studio would refuse", () => {
    expect(costQuestion({ ...base, allowed: false, reason: "the month's cap would be passed" })).toEqual({ text: "The Studio would not allow this: the month's cap would be passed.", proceed: null, spends: false });
  });

  it("ends a sentence once", () => {
    expect(sentence("live conversion is off")).toBe("live conversion is off.");
    expect(sentence("Done. ")).toBe("Done.");
  });
});
