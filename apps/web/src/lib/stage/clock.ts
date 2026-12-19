/**
 * A steady clock for drawing, taken from an <audio> element's `currentTime`.
 *
 * `currentTime` is the only clock that follows what is actually heard (buffering, seeking, the device's
 * own speed), but browsers refresh it in steps that can be coarser than a frame. The clock below runs
 * forward by the frame time between refreshes and pulls gently towards each fresh reading, so the mouth
 * moves smoothly and still cannot drift from the sound. No Web Audio is involved.
 */
export class MediaClock {
  private reading = 0;
  private estimate = 0;
  private lastNow: number | null = null;
  private staleFor = 0;

  /** More than this between the estimate and a fresh reading means a seek or a stall: jump, do not glide. */
  static readonly JUMP_S = 0.12;
  /** With no fresh reading for this long the sound has stopped coming: hold instead of running on. */
  static readonly STALL_S = 0.3;

  /**
   * @param mediaTime `audio.currentTime` read just now, seconds
   * @param nowMs a monotonic clock (`performance.now()`), milliseconds
   * @param playing whether the element is playing
   * @param rate `audio.playbackRate`
   * @returns the time to draw, seconds
   */
  update(mediaTime: number, nowMs: number, playing: boolean, rate: number = 1): number {
    const dt = this.lastNow === null ? 0 : Math.max(0, (nowMs - this.lastNow) / 1000);
    this.lastNow = nowMs;
    const fresh = mediaTime !== this.reading;
    this.reading = mediaTime;

    if (!playing) {
      this.staleFor = 0;
      this.estimate = mediaTime;
      return this.estimate;
    }

    const predicted = this.estimate + dt * rate;
    if (fresh) {
      this.staleFor = 0;
      const error = mediaTime - predicted;
      // A reading is exact at the moment it changes, so it corrects the estimate; small errors are eased in.
      this.estimate = Math.abs(error) > MediaClock.JUMP_S ? mediaTime : Math.max(this.estimate, predicted + 0.25 * error);
    } else {
      this.staleFor += dt;
      this.estimate = this.staleFor > MediaClock.STALL_S ? mediaTime : predicted;
    }
    return this.estimate;
  }

  reset(): void {
    this.reading = 0;
    this.estimate = 0;
    this.lastNow = null;
    this.staleFor = 0;
  }
}
