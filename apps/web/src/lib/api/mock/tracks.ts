/** Mock library: deterministic, obviously-fake track metadata. */
import type { Track } from "../types";
import { hashString, mulberry32, pick } from "./rng";

const ADJECTIVES = [
  "Paper", "Slow", "Neon", "Quiet", "Borrowed", "Second", "Glass", "Winter",
  "Loose", "Static", "Tidal", "Hollow", "Amber", "Northern", "Folded", "Late",
] as const;

const NOUNS = [
  "Lanterns", "Signal", "Harbour", "Orbit", "Staircase", "Weather", "Circuit",
  "Postcard", "Meridian", "Engine", "Garden", "Tape", "Shoreline", "Clockwork",
  "Atlas", "Window",
] as const;

const ARTISTS = [
  "The Placeholder Quartet", "Mock Orchestra", "Sample & Hold", "Fixture Four",
  "Test Signal", "Null Pointer Trio", "Dummy Data Collective", "Sine Language",
  "Dry Run Brass Band", "Stub Records All-Stars",
] as const;

const ALBUMS = ["Fixtures Vol. 1", "Fixtures Vol. 2", "Unit Tests", "Seed 42", null] as const;

const GENRES = [
  "Electronic", "Rock", "Hip-Hop", "Folk", "Pop", "Instrumental",
  "Experimental", "Jazz",
] as const;

const LICENSES = [
  { name: "CC BY 4.0", url: "https://creativecommons.org/licenses/by/4.0/" },
  { name: "CC BY-NC-SA 3.0", url: "https://creativecommons.org/licenses/by-nc-sa/3.0/" },
  { name: "CC BY-NC-ND 4.0", url: "https://creativecommons.org/licenses/by-nc-nd/4.0/" },
  { name: "CC BY-SA 4.0", url: "https://creativecommons.org/licenses/by-sa/4.0/" },
  { name: "CC0 1.0", url: "https://creativecommons.org/publicdomain/zero/1.0/" },
] as const;

export const MOCK_TRACK_COUNT = 120;

function buildTracks(): Track[] {
  const tracks: Track[] = [];
  const used = new Set<string>();
  for (let i = 0; i < MOCK_TRACK_COUNT; i++) {
    const id = String(1042 + i * 1291).padStart(6, "0");
    const rand = mulberry32(hashString(`track:${id}`));
    let title = `${pick(rand, ADJECTIVES)} ${pick(rand, NOUNS)}`;
    while (used.has(title)) title = `${pick(rand, ADJECTIVES)} ${pick(rand, NOUNS)}`;
    used.add(title);
    const license = pick(rand, LICENSES);
    tracks.push({
      id,
      title,
      artist: pick(rand, ARTISTS),
      album: pick(rand, ALBUMS),
      genre: pick(rand, GENRES),
      duration_s: 30,
      license: { name: license.name, url: license.url },
      // Every 9th track has no attribution link and every 13th no preview,
      // so the UI's "unavailable" states get exercised.
      fma_url: i % 9 === 8 ? null : "https://freemusicarchive.org/",
      audio_url: i % 13 === 12 ? null : `/mock-audio/${id}`,
    });
  }
  return tracks;
}

let cache: Track[] | null = null;

export function mockTracks(): Track[] {
  if (!cache) cache = buildTracks();
  return cache;
}

export function mockTrackById(id: string): Track | undefined {
  return mockTracks().find((t) => t.id === id);
}
