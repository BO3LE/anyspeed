#!/usr/bin/env python3
"""Extract the paper's stretched test queries from the (fully downloaded) Zenodo zip.

Writes  <out>/tempo-X_XXX/NNN/NNNNNN.wav  for the 15 stretch factors. Only
members whose names match that exact pattern are extracted, and the output path
is rebuilt from the matched pieces, so nothing in the archive can choose where a
file lands.

    python pipeline/extract_testset.py data/raw/peaknetfp_testset/query_stretch.zip data/raw/peaknetfp_testset/query_stretch
"""

from __future__ import annotations

import os
import re
import sys
import zipfile

MEMBER = re.compile(r"^query_stretch/(tempo-\d_\d{3})/(\d{3})/(\d{6})\.wav$")


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    zip_path, out = sys.argv[1], sys.argv[2]
    counts: dict[str, int] = {}
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            m = MEMBER.match(info.filename)
            if not m:
                continue
            tempo, folder, track = m.groups()
            dst_dir = os.path.join(out, tempo, folder)
            dst = os.path.join(dst_dir, f"{track}.wav")
            if not (os.path.exists(dst) and os.path.getsize(dst) == info.file_size):
                os.makedirs(dst_dir, exist_ok=True)
                with zf.open(info) as src, open(dst, "wb") as fh:
                    fh.write(src.read())
            counts[tempo] = counts.get(tempo, 0) + 1
    for tempo in sorted(counts):
        print(f"  {tempo}: {counts[tempo]} files")
    print(f"{sum(counts.values())} files in {len(counts)} folders under {out}")
    return 0 if len(counts) == 15 and all(v == 500 for v in counts.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
