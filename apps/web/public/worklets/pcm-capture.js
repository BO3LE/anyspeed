/**
 * AudioWorklet processor that forwards raw microphone PCM to the main thread.
 * Mixes all input channels to mono and posts Float32Array chunks of 2048 frames.
 * Loaded by src/lib/audio/capture.ts.
 */
class PcmCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new Float32Array(2048);
    this.filled = 0;
    this.port.onmessage = (event) => {
      if (event.data === "flush") {
        this.flush();
        this.port.postMessage({ type: "flushed" });
      }
    };
  }

  flush() {
    if (this.filled === 0) return;
    const chunk = this.buffer.slice(0, this.filled);
    this.port.postMessage({ type: "chunk", samples: chunk }, [chunk.buffer]);
    this.filled = 0;
  }

  process(inputs) {
    const input = inputs[0];
    if (input && input.length > 0 && input[0]) {
      const channels = input.length;
      const frames = input[0].length;
      for (let i = 0; i < frames; i++) {
        let sum = 0;
        for (let c = 0; c < channels; c++) sum += input[c][i];
        this.buffer[this.filled++] = sum / channels;
        if (this.filled === this.buffer.length) this.flush();
      }
    }
    return true;
  }
}

registerProcessor("pcm-capture", PcmCaptureProcessor);
