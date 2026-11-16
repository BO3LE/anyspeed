import { describe, expect, it } from "vitest";
import { decodeWavPcm16, encodeWavPcm16, readWavInfo } from "./wav";

describe("encodeWavPcm16", () => {
  it("writes a 44-byte header for mono 16-bit PCM", () => {
    const buf = encodeWavPcm16(new Float32Array(8000), 8000);
    expect(buf.byteLength).toBe(44 + 16000);
    const info = readWavInfo(buf);
    expect(info).toMatchObject({ sampleRate: 8000, channels: 1, bitsPerSample: 16, frames: 8000 });
    expect(info?.durationS).toBe(1);
    const view = new DataView(buf);
    expect(view.getUint32(4, true)).toBe(36 + 16000); // RIFF size
    expect(view.getUint16(20, true)).toBe(1); // PCM
    expect(view.getUint32(28, true)).toBe(16000); // byte rate
  });

  it("round-trips samples and clips out-of-range values", () => {
    const input = new Float32Array([0, 0.5, -0.5, 1, -1, 2, -2]);
    const decoded = decodeWavPcm16(encodeWavPcm16(input, 8000));
    expect(decoded?.sampleRate).toBe(8000);
    const out = Array.from(decoded!.samples);
    expect(out[0]).toBe(0);
    expect(out[1]).toBeCloseTo(0.5, 3);
    expect(out[2]).toBeCloseTo(-0.5, 3);
    expect(out[3]).toBeCloseTo(1, 3);
    expect(out[4]).toBe(-1);
    expect(out[5]).toBeCloseTo(1, 3);
    expect(out[6]).toBe(-1);
  });

  it("rejects non-WAV data", () => {
    expect(readWavInfo(new ArrayBuffer(100))).toBeNull();
    expect(readWavInfo(new ArrayBuffer(10))).toBeNull();
  });
});
