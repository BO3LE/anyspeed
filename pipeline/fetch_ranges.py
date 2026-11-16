#!/usr/bin/env python3
"""Resumable, partial download of a big remote zip over HTTP range requests.

The paper's test set is one 3.5 GB zip on Zenodo and the connection here drops
often. This tool keeps a sparse local copy of the zip and fills in only the
byte ranges that are asked for, in chunks, retrying each chunk on failure and
remembering which chunks are done. Because the local file has the same layout
as the remote one, Python's ``zipfile`` can read any member whose bytes are
present.

Usage:
    fetch_ranges.py URL OUT.zip --list                 # fetch directory, print member names
    fetch_ranges.py URL OUT.zip --prefix tempo-1_000/  # fetch only matching members
    fetch_ranges.py URL OUT.zip --all                  # fetch everything that is missing

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed

CHUNK = 4 * 1024 * 1024
TAIL = 6 * 1024 * 1024          # enough for the central directory of a few thousand members


def remote_size(url: str) -> int:
    req = urllib.request.Request(url, headers={"Range": "bytes=0-0", "User-Agent": "range-fetch/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        cr = r.headers.get("Content-Range", "")
        if "/" not in cr:
            raise RuntimeError("server did not answer the range request (no Content-Range)")
        return int(cr.rsplit("/", 1)[1])


def fetch_chunk(url: str, start: int, end: int, attempts: int = 12) -> bytes:
    """Fetch bytes [start, end] inclusive, retrying with backoff."""
    last = None
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}", "User-Agent": "range-fetch/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                if r.status != 206:
                    raise RuntimeError(f"expected 206, got {r.status}")
                data = r.read()
            if len(data) != end - start + 1:
                raise RuntimeError(f"short read: {len(data)} of {end - start + 1}")
            return data
        except Exception as exc:  # noqa: BLE001 - network errors of every kind are retried
            last = exc
            time.sleep(min(30, 2 + attempt * 3))
    raise RuntimeError(f"chunk {start}-{end} failed after {attempts} attempts: {last}")


class SparseZip:
    def __init__(self, url: str, path: str, chunk: int = CHUNK, threads: int = 1):
        self.url = url
        self.path = path
        self.chunk = chunk
        self.threads = max(1, threads)
        self.state_path = path + ".parts.json"
        self.size = remote_size(url)
        self.n_chunks = (self.size + chunk - 1) // chunk
        self.done: set[int] = set()
        self._lock = threading.Lock()
        state = None
        if os.path.exists(self.state_path) and os.path.exists(path) and os.path.getsize(path) == self.size:
            with open(self.state_path) as fh:
                state = json.load(fh)
        if state and state.get("size") == self.size and state.get("chunk") == chunk:
            self.done = set(state["done"])
        else:
            with open(path, "wb") as fh:           # sparse file of the full size
                fh.truncate(self.size)
            self._save()

    def _save(self) -> None:
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump({"size": self.size, "chunk": self.chunk, "done": sorted(self.done)}, fh)
        os.replace(tmp, self.state_path)

    def ensure_many(self, spans: list[tuple[int, int]], label: str = "") -> None:
        """Make sure every byte range [start, end) in ``spans`` is present locally."""
        todo: set[int] = set()
        for start, end in spans:
            if end <= start:
                continue
            todo.update(c for c in range(start // self.chunk, (end - 1) // self.chunk + 1) if c not in self.done)
        todo_list = sorted(todo)
        if not todo_list:
            return
        t0 = time.time()
        got = 0
        finished = 0

        def work(c: int) -> tuple[int, bytes]:
            s = c * self.chunk
            e = min(self.size, s + self.chunk) - 1
            return c, fetch_chunk(self.url, s, e)

        with open(self.path, "r+b") as fh, ThreadPoolExecutor(self.threads) as pool:
            futures = [pool.submit(work, c) for c in todo_list]
            for fut in as_completed(futures):
                c, data = fut.result()
                with self._lock:
                    fh.seek(c * self.chunk)
                    fh.write(data)
                    self.done.add(c)
                    got += len(data)
                    finished += 1
                    if finished % 16 == 0 or finished == len(todo_list):
                        fh.flush()
                        self._save()
                        rate = got / max(time.time() - t0, 1e-6) / 1e6
                        print(f"  {label} {finished}/{len(todo_list)} chunks  {got / 1e6:,.0f} MB  {rate:.2f} MB/s", flush=True)
        self._save()

    def ensure(self, start: int, end: int, label: str = "") -> None:
        self.ensure_many([(start, end)], label)

    def members(self, tail: int = TAIL) -> list[zipfile.ZipInfo]:
        self.ensure(max(0, self.size - tail), self.size, "directory")
        with zipfile.ZipFile(self.path) as zf:
            return zf.infolist()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("out")
    ap.add_argument("--list", action="store_true", help="print member names and sizes")
    ap.add_argument("--prefix", action="append", default=[], help="fetch members whose name contains this text (repeatable)")
    ap.add_argument("--all", action="store_true", help="fetch every missing byte")
    ap.add_argument("--names-file", default=None, help="file with one exact member name per line to fetch")
    ap.add_argument("--chunk-kb", type=int, default=CHUNK // 1024, help="chunk size; use a small one for many scattered small members")
    ap.add_argument("--tail-mb", type=int, default=TAIL // (1024 * 1024), help="bytes at the end of the zip that hold its directory")
    ap.add_argument("--threads", type=int, default=1)
    args = ap.parse_args()

    sz = SparseZip(args.url, args.out, chunk=args.chunk_kb * 1024, threads=args.threads)
    infos = sz.members(args.tail_mb * 1024 * 1024)
    print(f"remote size {sz.size:,} bytes, {len(infos)} members, {len(sz.done)}/{sz.n_chunks} chunks present", flush=True)

    if args.list:
        for info in infos:
            print(f"{info.file_size:>12,}  {info.filename}")
        return 0

    if args.all:
        sz.ensure(0, sz.size, "all")
        print("complete", flush=True)
        return 0

    # A member's bytes run from its local header to the next member's header.
    offsets = sorted(i.header_offset for i in infos)
    cd_start = min(sz.size, max(offsets) + 1)
    next_offset = {o: (offsets[k + 1] if k + 1 < len(offsets) else None) for k, o in enumerate(offsets)}
    exact = set()
    if args.names_file:
        with open(args.names_file) as fh:
            exact = {line.strip() for line in fh if line.strip()}
    wanted = [i for i in infos if not i.is_dir() and (i.filename in exact or any(p in i.filename for p in args.prefix))]
    print(f"{len(wanted)} members selected", flush=True)
    spans = []
    for info in wanted:
        end = next_offset[info.header_offset]
        if end is None:  # last member: header + name + extra + data (+ optional descriptor)
            end = min(sz.size, info.header_offset + 30 + len(info.filename.encode()) + 1024 + info.compress_size + 32)
        spans.append((info.header_offset, end))
    spans.sort()
    merged: list[list[int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    del cd_start
    sz.ensure_many([(a, b) for a, b in merged], "members")
    print("ranges present", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
