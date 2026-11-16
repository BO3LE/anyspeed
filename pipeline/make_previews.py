#!/usr/bin/env python3
"""Make the web previews: one normal-quality MP3 per library track.

The engines work on the 8 kHz clips of the paper's test set, which sound like a
telephone. For listening (Library, Speed Lab) the same 30-second excerpts are
taken at full quality from the FMA "medium" archive - the test set was cut from
those files - and re-encoded to a uniform, web-friendly MP3 with tags and cover
art removed.

Input is a (possibly sparse) local copy of fma_medium.zip, see fetch_ranges.py.

    python pipeline/make_previews.py --zip data/raw/fma_medium/fma_medium.zip \
        --tracks services/api/data/tracks.json --out data/library/previews
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor


def encode(ffmpeg: str, src_bytes: bytes, dst: str, bitrate: str) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        tmp.write(src_bytes)
        tmp_path = tmp.name
    try:
        part = dst + ".part"
        r = subprocess.run(
            [ffmpeg, "-v", "error", "-y", "-i", tmp_path, "-vn", "-map_metadata", "-1", "-ac", "2", "-ar", "44100",
             "-codec:a", "libmp3lame", "-b:a", bitrate, "-f", "mp3", part],
            capture_output=True, text=True,
        )
        if r.returncode != 0 or not os.path.exists(part) or os.path.getsize(part) < 10_000:
            return False, (r.stderr or "empty output").strip()[:200]
        os.replace(part, dst)
        return True, ""
    finally:
        os.unlink(tmp_path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", required=True)
    ap.add_argument("--tracks", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bitrate", default="96k")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--ffmpeg", default=os.path.join(os.path.dirname(sys.executable), "ffmpeg"))
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    with open(args.tracks, encoding="utf-8") as fh:
        ids = [t["id"] for t in json.load(fh)]

    failures: list[tuple[str, str]] = []
    done = 0
    with zipfile.ZipFile(args.zip) as zf:
        def work(track_id: str):
            dst = os.path.join(args.out, f"{track_id}.mp3")       # fixed local name
            if os.path.exists(dst) and os.path.getsize(dst) > 10_000:
                return track_id, True, ""
            try:
                data = zf.read(f"fma_medium/{track_id[:3]}/{track_id}.mp3")
            except Exception as exc:  # noqa: BLE001 - missing bytes in a sparse zip show up as CRC/format errors
                return track_id, False, f"read failed: {exc}"
            ok, err = encode(args.ffmpeg, data, dst, args.bitrate)
            return track_id, ok, err

        # zipfile reads are serialised internally; the encoding is what runs in parallel
        with ThreadPoolExecutor(args.workers) as pool:
            for track_id, ok, err in pool.map(work, ids):
                done += 1
                if not ok:
                    failures.append((track_id, err))
                if done % 100 == 0 or done == len(ids):
                    print(f"  {done}/{len(ids)}", flush=True)

    total = sum(os.path.getsize(os.path.join(args.out, f)) for f in os.listdir(args.out) if f.endswith(".mp3"))
    print(f"{len(ids) - len(failures)} previews, {total / 1e6:.1f} MB in {args.out}")
    for track_id, err in failures:
        print(f"  FAILED {track_id}: {err}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
