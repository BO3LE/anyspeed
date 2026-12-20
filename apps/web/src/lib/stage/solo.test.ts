import { describe, expect, it } from "vitest";
import { createSoloGroup, type SoloMember } from "./solo";

/** An <audio> element reduced to what the group uses. */
function element(name: string) {
  const listeners = new Set<() => void>();
  const member: SoloMember & { name: string; start(): void; listeners: Set<() => void> } = {
    name,
    paused: true,
    listeners,
    pause() {
      this.paused = true;
    },
    start() {
      this.paused = false;
      for (const listener of [...listeners]) listener();
    },
    addEventListener: (_type, listener) => void listeners.add(listener),
    removeEventListener: (_type, listener) => void listeners.delete(listener),
  };
  return member;
}

describe("one sound at a time", () => {
  it("pauses the others when one starts, however it was started", () => {
    const group = createSoloGroup();
    const [stage, original, preview] = [element("stage"), element("original"), element("preview")];
    for (const member of [stage, original, preview]) group.join(member);
    stage.start();
    expect(stage.paused).toBe(false);
    original.start();
    expect([stage.paused, original.paused, preview.paused]).toEqual([true, false, true]);
    preview.start();
    expect([stage.paused, original.paused, preview.paused]).toEqual([true, true, false]);
  });

  it("can quiet the others before the start, inside the tap", () => {
    const group = createSoloGroup();
    const [stage, preview] = [element("stage"), element("preview")];
    group.join(stage);
    group.join(preview);
    stage.start();
    group.quietOthers(preview);
    expect(stage.paused).toBe(true);
    group.quietOthers(null);
    expect(preview.paused).toBe(true);
  });

  it("counts an element once and lets it leave", () => {
    const group = createSoloGroup();
    const [stage, preview] = [element("stage"), element("preview")];
    group.join(stage);
    const leave = group.join(preview);
    group.join(preview);
    expect(preview.listeners.size).toBe(1);
    leave();
    leave();
    expect(preview.listeners.size).toBe(0);
    stage.start();
    preview.start();
    expect(stage.paused).toBe(false); // the preview is no longer in the group
  });
});
