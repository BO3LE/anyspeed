export type AudioErrorCode =
  | "unsupported"
  | "insecure_context"
  | "permission_denied"
  | "no_microphone"
  | "mic_busy"
  | "decode_failed"
  | "too_short"
  | "fetch_failed"
  | "stretch_failed";

/** An audio problem the UI can explain to the user. */
export class AudioError extends Error {
  readonly code: AudioErrorCode;
  constructor(code: AudioErrorCode, message: string) {
    super(message);
    this.name = "AudioError";
    this.code = code;
  }
}
