import { describe, expect, it } from "vitest";
import { claimPlaybackSession, showFile, startInTap, toggleInTap, type AudioLike } from "./playback";

/** An <audio> element reduced to what the Stage touches, recording the order of what was done to it. */
function element(over: { src?: string; refuse?: boolean; throwOnPlay?: boolean; lockedTime?: boolean } = {}) {
  const log: string[] = [];
  let src = over.src ?? "";
  let time = 0;
  const audio: AudioLike = {
    getAttribute: (name) => (name === "src" && src !== "" ? src : null),
    get src() {
      return src;
    },
    set src(value: string) {
      src = value;
      time = 0;
      audio.paused = true;
      log.push(`src=${value}`);
    },
    get currentTime() {
      return time;
    },
    set currentTime(value: number) {
      if (over.lockedTime) throw new Error("InvalidStateError");
      time = value;
      log.push(`time=${value}`);
    },
    paused: true,
    play() {
      log.push("play");
      if (over.throwOnPlay) throw new Error("NotSupportedError");
      if (over.refuse) return Promise.reject(new DOMException("no gesture", "NotAllowedError"));
      audio.paused = false;
      return Promise.resolve();
    },
    pause() {
      log.push("pause");
      audio.paused = true;
    },
  };
  return { audio, log };
}

describe("claimPlaybackSession", () => {
  it("sets the iOS audio session to playback", () => {
    const nav = { audioSession: { type: "auto" } };
    expect(claimPlaybackSession(nav)).toBe(true);
    expect(nav.audioSession.type).toBe("playback");
  });
  it("does nothing, and says so, where there is no audio session", () => {
    expect(claimPlaybackSession({})).toBe(false);
    expect(claimPlaybackSession(undefined)).toBe(false);
  });
  it("survives a browser that refuses the change", () => {
    const nav = { audioSession: Object.defineProperty({}, "type", { get: () => "auto", set: () => { throw new Error("no"); } }) };
    expect(claimPlaybackSession(nav)).toBe(false);
  });
});

describe("showFile", () => {
  it("gives the element a new file", () => {
    const { audio, log } = element({ src: "/a.mp3" });
    expect(showFile(audio, "/b.mp3")).toBe(true);
    expect(log).toEqual(["src=/b.mp3"]);
  });
  it("leaves the element alone when it already has the file, so that playback is not restarted", () => {
    const { audio, log } = element({ src: "/a.mp3" });
    expect(showFile(audio, "/a.mp3")).toBe(false);
    expect(log).toEqual([]);
  });
});

describe("startInTap", () => {
  it("claims the session, sets the file and calls play() before it returns", () => {
    const { audio, log } = element({ src: "/a.mp3" });
    const nav = { audioSession: { type: "auto" } };
    const pending = startInTap(audio, { src: "/b.mp3", nav });
    // Synchronously, before any await: this is what keeps the start inside the tap.
    expect(log).toEqual(["src=/b.mp3", "play"]);
    expect(nav.audioSession.type).toBe("playback");
    return expect(pending).resolves.toBe(true);
  });
  it("starts the new file at the given place, and only when the file really changed", async () => {
    const changed = element({ src: "/a.mp3" });
    await startInTap(changed.audio, { src: "/b.mp3", at: 4.2 });
    expect(changed.log).toEqual(["src=/b.mp3", "time=4.2", "play"]);
    const same = element({ src: "/a.mp3" });
    await startInTap(same.audio, { src: "/a.mp3", at: 4.2 });
    expect(same.log).toEqual(["play"]);
  });
  it("starts from the beginning when the browser will not take a position yet", async () => {
    const { audio, log } = element({ src: "/a.mp3", lockedTime: true });
    await expect(startInTap(audio, { src: "/b.mp3", at: 3 })).resolves.toBe(true);
    expect(log).toEqual(["src=/b.mp3", "play"]);
  });
  it("carries on with the current file when none is given", async () => {
    const { audio, log } = element({ src: "/a.mp3" });
    await expect(startInTap(audio)).resolves.toBe(true);
    expect(log).toEqual(["play"]);
  });
  it("resolves to false, and never rejects, when the browser refuses", async () => {
    await expect(startInTap(element({ refuse: true }).audio, { src: "/b.mp3" })).resolves.toBe(false);
    await expect(startInTap(element({ throwOnPlay: true }).audio)).resolves.toBe(false);
  });
});

describe("toggleInTap", () => {
  it("plays when paused and pauses when playing", async () => {
    const { audio, log } = element({ src: "/a.mp3" });
    await expect(toggleInTap(audio, {})).resolves.toBe(true);
    await expect(toggleInTap(audio, {})).resolves.toBe(false);
    expect(log).toEqual(["play", "pause"]);
  });
});
