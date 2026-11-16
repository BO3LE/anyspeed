/** Minimal 16-bit PCM mono WAV encoder / header reader. */

export interface WavInfo {
  sampleRate: number;
  channels: number;
  bitsPerSample: number;
  frames: number;
  durationS: number;
  dataOffset: number;
}

/** Encode mono float samples (−1..1) as a 16-bit PCM RIFF/WAVE file. */
export function encodeWavPcm16(
  samples: Float32Array,
  sampleRate: number,
): ArrayBuffer {
  const bytesPerSample = 2;
  const dataBytes = samples.length * bytesPerSample;
  const buffer = new ArrayBuffer(44 + dataBytes);
  const view = new DataView(buffer);

  writeAscii(view, 0, "RIFF");
  view.setUint32(4, 36 + dataBytes, true);
  writeAscii(view, 8, "WAVE");
  writeAscii(view, 12, "fmt ");
  view.setUint32(16, 16, true); // fmt chunk size
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * bytesPerSample, true); // byte rate
  view.setUint16(32, bytesPerSample, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  writeAscii(view, 36, "data");
  view.setUint32(40, dataBytes, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    // Asymmetric scaling keeps −1 → −32768 and +1 → +32767 without wrapping.
    view.setInt16(offset, Math.round(s < 0 ? s * 0x8000 : s * 0x7fff), true);
    offset += 2;
  }
  return buffer;
}

export function wavBlob(samples: Float32Array, sampleRate: number): Blob {
  return new Blob([encodeWavPcm16(samples, sampleRate)], { type: "audio/wav" });
}

/** Read the header of a PCM WAV file. Returns null if it is not one. */
export function readWavInfo(buffer: ArrayBuffer): WavInfo | null {
  if (buffer.byteLength < 44) return null;
  const view = new DataView(buffer);
  if (readAscii(view, 0, 4) !== "RIFF" || readAscii(view, 8, 4) !== "WAVE") {
    return null;
  }
  let pos = 12;
  let sampleRate = 0;
  let channels = 0;
  let bitsPerSample = 0;
  while (pos + 8 <= buffer.byteLength) {
    const id = readAscii(view, pos, 4);
    const size = view.getUint32(pos + 4, true);
    if (id === "fmt ") {
      channels = view.getUint16(pos + 10, true);
      sampleRate = view.getUint32(pos + 12, true);
      bitsPerSample = view.getUint16(pos + 22, true);
    } else if (id === "data") {
      if (!sampleRate || !channels || !bitsPerSample) return null;
      const bytes = Math.min(size, buffer.byteLength - (pos + 8));
      const frames = Math.floor(bytes / (channels * (bitsPerSample / 8)));
      return {
        sampleRate,
        channels,
        bitsPerSample,
        frames,
        durationS: frames / sampleRate,
        dataOffset: pos + 8,
      };
    }
    pos += 8 + size + (size % 2);
  }
  return null;
}

/** Decode a 16-bit PCM WAV (first channel only) back to floats. */
export function decodeWavPcm16(buffer: ArrayBuffer): {
  samples: Float32Array;
  sampleRate: number;
} | null {
  const info = readWavInfo(buffer);
  if (!info || info.bitsPerSample !== 16) return null;
  const view = new DataView(buffer);
  const out = new Float32Array(info.frames);
  const stride = info.channels * 2;
  for (let i = 0; i < info.frames; i++) {
    out[i] = view.getInt16(info.dataOffset + i * stride, true) / 0x8000;
  }
  return { samples: out, sampleRate: info.sampleRate };
}

function writeAscii(view: DataView, offset: number, text: string) {
  for (let i = 0; i < text.length; i++) {
    view.setUint8(offset + i, text.charCodeAt(i));
  }
}

function readAscii(view: DataView, offset: number, length: number): string {
  let s = "";
  for (let i = 0; i < length; i++) s += String.fromCharCode(view.getUint8(offset + i));
  return s;
}
