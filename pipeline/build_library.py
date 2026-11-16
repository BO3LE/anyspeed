#!/usr/bin/env python3
"""Build the song library from the paper's own test set.

The library is the 500 Free Music Archive clips (30 s, 8 kHz mono) that
PeakNetFP is evaluated on - the ``tempo-1_000`` (unstretched) folder of the
"PeakNetFP time-stretched test dataset" (Zenodo 10.5281/zenodo.15646861,
CC BY-SA 4.0), which itself comes from the neural-audio-fp dataset. File names
are FMA track ids, so titles, artists and licences are joined from the FMA
metadata dump (``raw_tracks.csv``).

Outputs
    <out-audio>/<id>.wav          the clips, one file per track
    <out-tracks>                  tracks.json for the API (index order = sorted id)

Standard library only.

    python pipeline/build_library.py \
        --zip data/raw/peaknetfp_testset/query_stretch.zip \
        --fma-tracks data/raw/fma_metadata/extracted/raw_tracks.csv \
        --out-audio data/library/wav --out-tracks services/api/data/tracks.json
"""

from __future__ import annotations

import argparse
import ast
import csv
import html
import json
import os
import re
import sys
import wave
import zipfile

FOLDER = "query_stretch/tempo-1_000/"
MEMBER = re.compile(r"^query_stretch/tempo-1_000/\d{3}/(\d{6})\.wav$")


def clean(text: str | None) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def first_genre(raw: str) -> str | None:
    try:
        genres = ast.literal_eval(raw) if raw else []
    except (ValueError, SyntaxError):
        return None
    for g in genres or []:
        title = clean(g.get("genre_title")) if isinstance(g, dict) else ""
        if title:
            return title
    return None


def https(url: str | None) -> str | None:
    url = (url or "").strip()
    if not url:
        return None
    return re.sub(r"^http://", "https://", url)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", required=True)
    ap.add_argument("--fma-tracks", required=True)
    ap.add_argument("--out-audio", required=True)
    ap.add_argument("--out-tracks", required=True)
    args = ap.parse_args()

    os.makedirs(args.out_audio, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.out_tracks)), exist_ok=True)

    # 1) extract the 500 clips (fixed local names; nothing from the archive decides a path)
    durations: dict[str, float] = {}
    with zipfile.ZipFile(args.zip) as zf:
        members = [(m.group(1), info) for info in zf.infolist() for m in [MEMBER.match(info.filename)] if m]
        members.sort()
        for track_id, info in members:
            dst = os.path.join(args.out_audio, f"{track_id}.wav")
            if not (os.path.exists(dst) and os.path.getsize(dst) == info.file_size):
                with zf.open(info) as src, open(dst, "wb") as fh:
                    fh.write(src.read())
            with wave.open(dst, "rb") as w:
                if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (8000, 1, 2):
                    raise SystemExit(f"{dst}: expected 8 kHz mono 16-bit PCM")
                durations[track_id] = w.getnframes() / 8000.0
    print(f"extracted {len(durations)} clips to {args.out_audio}")

    # 2) join FMA metadata
    csv.field_size_limit(10**9)
    wanted = {int(t): t for t in durations}
    meta: dict[str, dict] = {}
    with open(args.fma_tracks, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                tid = int(row["track_id"])
            except (TypeError, ValueError):
                continue
            if tid in wanted:
                meta[wanted[tid]] = row

    tracks = []
    missing = []
    for track_id in sorted(durations):
        row = meta.get(track_id)
        if row is None:
            missing.append(track_id)
            row = {}
        tracks.append(
            {
                "id": track_id,
                "title": clean(row.get("track_title")) or f"FMA track {int(track_id)}",
                "artist": clean(row.get("artist_name")) or "Unknown artist",
                "album": clean(row.get("album_title")) or None,
                "genre": first_genre(row.get("track_genres", "")),
                "duration_s": round(durations[track_id], 2),
                "license": {"name": clean(row.get("license_title")) or "See track page", "url": https(row.get("license_url"))},
                "fma_url": https(row.get("track_url")),
                "audio_file": f"{track_id}.mp3",
            }
        )
    with open(args.out_tracks, "w", encoding="utf-8") as fh:
        json.dump(tracks, fh, ensure_ascii=False, indent=1)
    print(f"wrote {len(tracks)} tracks to {args.out_tracks}  (no metadata for {len(missing)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
