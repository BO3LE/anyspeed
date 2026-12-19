/** Site-wide constants. */

export const SITE_NAME = "AnySpeed";
export const SITE_TAGLINE = "Song recognition that still works when the song is sped up or slowed down.";
export const SITE_DESCRIPTION =
  "AnySpeed identifies a song from a 10-second clip even when it is played from 0.5× to 2× speed. It runs a classic Shazam-style matcher and the PeakNetFP neural fingerprint (ISMIR 2025) side by side and shows how each one saw the clip.";

export const NAV_LINKS = [
  { href: "/identify", label: "Identify" },
  { href: "/speed-lab", label: "Speed Lab" },
  { href: "/evaluation", label: "Evaluation" },
  { href: "/library", label: "Library" },
  { href: "/history", label: "History" },
  { href: "/about", label: "About" },
] as const;

/** Optional link to the team's AI build-log site. Hidden when unset. */
export const LOGS_URL: string | null = process.env.NEXT_PUBLIC_LOGS_URL?.trim() || null;

/**
 * The singer's 3D model (.glb with Oculus viseme morph targets), e.g. "/models/singer.glb".
 * Unset means there is no model yet: the Speed Lab then leaves the singer card out
 * and never loads the 3D code.
 */
export const SINGER_MODEL_URL: string | null = process.env.NEXT_PUBLIC_SINGER_MODEL_URL?.trim() || null;

export function siteUrl(): string {
  const explicit = process.env.NEXT_PUBLIC_SITE_URL?.trim();
  if (explicit) return explicit.replace(/\/+$/, "");
  const vercel = process.env.VERCEL_PROJECT_PRODUCTION_URL ?? process.env.VERCEL_URL;
  if (vercel) return `https://${vercel}`;
  return "http://localhost:3000";
}

export const ENGINES = {
  classic: {
    name: "Classic",
    long: "Classic (Shazam-style)",
    paper: "Wang, 2003 / 2006",
    blurb: "Pairs of spectral peaks hashed as (f1, f2, Δt).",
    color: "#F0418C",
  },
  peaknet: {
    name: "PeakNetFP",
    long: "PeakNetFP",
    paper: "Cortès-Sebastià et al., ISMIR 2025",
    blurb: "A small PointNet++ turns each 1 s of peaks into a 128-d fingerprint.",
    color: "#2FA8C4",
  },
} as const;
