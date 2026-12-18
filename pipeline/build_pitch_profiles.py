#!/usr/bin/env python3
"""Build pitch_profiles.npz: per-track reference spectra for the API's pitch estimate.

Same inputs as ``build_index.py`` (the library's 8 kHz mono WAVs); stores one
log-frequency spectrum per second per track (about 6 MB for 500 tracks).
Without this file the API still works, it just reports ``pitch_st: null``.
See docs/API_CONTRACT.md, "Pitch estimate".

    python pipeline/build_pitch_profiles.py --tracks services/api/data/tracks.json \
        --audio data/library/wav --out services/api/data
"""

from __future__ import annotations

import argparse
import json
import os

from anyspeed.pitch import PitchProfiles

from build_index import load_wav


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tracks", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    with open(args.tracks, encoding="utf-8") as fh:
        tracks = json.load(fh)
    clips = []
    for n, tr in enumerate(tracks, 1):
        clips.append(load_wav(os.path.join(args.audio, f"{tr['id']}.wav")))
        if n % 100 == 0 or n == len(tracks):
            print(f"  read {n}/{len(tracks)} tracks", flush=True)
    profiles = PitchProfiles.build(clips)           # same order as tracks.json, like the other indexes
    path = os.path.join(args.out, "pitch_profiles.npz")
    profiles.save(path)
    print(f"wrote {path}: {profiles.n_tracks} tracks, {os.path.getsize(path) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
