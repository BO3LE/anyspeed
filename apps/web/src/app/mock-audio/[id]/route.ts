/**
 * Mock-mode only: serves a synthesised preview clip for a mock track.
 * Returns 404 unless NEXT_PUBLIC_API_MOCK=1, so it does nothing in production.
 */
import { synthesizeTrack } from "@/lib/api/mock/synth";
import { encodeWavPcm16 } from "@/lib/audio/wav";

export async function GET(_request: Request, context: { params: Promise<{ id: string }> }) {
  if (process.env.NEXT_PUBLIC_API_MOCK !== "1") {
    return new Response("Not found", { status: 404 });
  }
  const { id } = await context.params;
  if (!/^\d{1,8}$/.test(id)) return new Response("Not found", { status: 404 });

  // Alternate sample rates so both the "8 kHz preview" and "normal rate" paths get exercised.
  const sampleRate = Number(id) % 2 === 0 ? 22050 : 8000;
  const { samples } = synthesizeTrack(id, { durationS: 30, sampleRate });
  return new Response(encodeWavPcm16(samples, sampleRate), {
    headers: {
      "Content-Type": "audio/wav",
      "Cache-Control": "public, max-age=3600",
    },
  });
}
