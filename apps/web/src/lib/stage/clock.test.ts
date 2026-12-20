import { describe, expect, it } from "vitest";
import { MediaClock } from "./clock";

/** Runs the clock at 60 frames a second against a media time that only refreshes every `step` seconds. */
function run(seconds: number, step: number, onFrame: (truth: number, drawn: number) => void, rate = 1) {
  const clock = new MediaClock();
  const frame = 1000 / 60;
  for (let now = 0; now <= seconds * 1000; now += frame) {
    const truth = (now / 1000) * rate;
    const reading = Math.floor(truth / step) * step;
    onFrame(truth, clock.update(reading, now, true, rate));
  }
}

describe("MediaClock", () => {
  it("follows a media time that refreshes in coarse steps, smoothly", () => {
    let worst = 0;
    let previous = -1;
    run(5, 0.04, (truth, drawn) => {
      if (truth > 0.5) worst = Math.max(worst, Math.abs(drawn - truth));
      expect(drawn).toBeGreaterThanOrEqual(previous);
      previous = drawn;
    });
    expect(worst).toBeLessThan(0.02);
  });

  it("follows a media time that refreshes every frame", () => {
    let worst = 0;
    run(3, 1 / 240, (truth, drawn) => {
      if (truth > 0.2) worst = Math.max(worst, Math.abs(drawn - truth));
    });
    expect(worst).toBeLessThan(0.006);
  });

  it("keeps up at other playback rates", () => {
    let worst = 0;
    run(4, 0.04, (truth, drawn) => {
      if (truth > 0.5) worst = Math.max(worst, Math.abs(drawn - truth));
    }, 1.5);
    expect(worst).toBeLessThan(0.03);
  });

  it("jumps on a seek instead of gliding", () => {
    const clock = new MediaClock();
    clock.update(1.0, 0, true);
    clock.update(1.016, 16, true);
    expect(clock.update(7.5, 32, true)).toBe(7.5);
    expect(clock.update(0.25, 48, true)).toBe(0.25);
  });

  it("reports the element's own time while paused", () => {
    const clock = new MediaClock();
    clock.update(2, 0, true);
    expect(clock.update(2.3, 500, false)).toBe(2.3);
    expect(clock.update(2.3, 9000, false)).toBe(2.3);
  });

  it("stops running on when the sound stalls", () => {
    const clock = new MediaClock();
    let drawn = 0;
    for (let now = 0; now <= 1000; now += 16) drawn = clock.update(3.0, now, true);
    expect(drawn).toBe(3.0);
  });

  it("starts from the reading, not from zero", () => {
    const clock = new MediaClock();
    expect(clock.update(4.2, 123456, true)).toBe(4.2);
  });
});
