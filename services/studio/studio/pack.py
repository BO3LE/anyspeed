"""Demo packs: finished performances as a folder the website plays with no Studio running.

A pack is what the contract calls a performance index (docs/STUDIO_CONTRACT.md, section 3): an
``index.json`` that lists ``performance.json`` files by relative path, each next to its audio and its
mouth and expression tracks. The Stage page reads it from ``apps/web/public/stage/pack`` or from the
Blob store (``NEXT_PUBLIC_STAGE_INDEX_URL``).

    python -m studio.pack --out ../../apps/web/public/stage/pack            # everything that qualifies
    python -m studio.pack --out /tmp/pack --id 01fc935f... --id da789331... # chosen performances

What goes in is decided here, not by hand:

* every manifest is read through the contract's own parser, so a pack cannot hold a performance the
  Stage would refuse, or a local result labelled as a voice conversion;
* ``mock`` performances and the built-in test tones are left out unless asked for: a demo pack is for
  listening;
* only the files the manifest names are copied, and ``pitch.json`` (which the Stage does not read) is
  dropped unless asked for;
* the unchanged excerpt a performance was made from (``original_url``, contract 1.2) is copied when
  the manifest names one, so the pack can play the original against the performance. It is part of
  the same licensed track, cut to the same seconds.

Building a pack never contacts ElevenLabs and never changes the Studio's own data. Publishing one is
a separate step that a person decides on.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from anyspeed_contracts import MAQAM_IDS, PERSONA_IDS, ContractError, Performance

from .provenance import StudioPerformance

INDEX_SCHEMA = "anyspeed.performance-index/1"
DEFAULT_ORIGINS = ("live", "cached", "local")
_PLAIN_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class PackError(RuntimeError):
    """The pack could not be built as asked. Nothing has been left half-written in the output folder."""


@dataclass
class PackReport:
    out_dir: Path
    included: list[dict] = field(default_factory=list)      # {"id", "folder", "persona_id", "maqam_id", "origin", "title", "bytes", "original"}
    skipped: list[dict] = field(default_factory=list)       # {"id", "reason"}

    @property
    def total_bytes(self) -> int:
        return sum(item["bytes"] for item in self.included)


def _slug(text: str, limit: int = 32) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:limit].strip("-") or "untitled"


def _folder_name(performance: Performance) -> str:
    what = performance.source.track_id or performance.source.title
    return f"{performance.persona_id}-{_slug(what)}-{performance.maqam_id or 'as-sung'}-{_slug(performance.id, 8)}"


def _order(performance: Performance) -> tuple:
    persona = PERSONA_IDS.index(performance.persona_id) if performance.persona_id in PERSONA_IDS else len(PERSONA_IDS)
    maqam = -1 if performance.maqam_id is None else MAQAM_IDS.index(performance.maqam_id)
    return (persona, performance.persona_id, performance.source.title.lower(), performance.source.start_s, maqam, performance.created_at, performance.id)


def _files_of(performance: Performance, *, with_pitch: bool) -> list[str]:
    names = [performance.audio_url, performance.visemes_url]
    if performance.expression_url:
        names.append(performance.expression_url)
    if with_pitch and performance.pitch_url:
        names.append(performance.pitch_url)
    for name in names:
        # A Studio manifest names files in its own folder. Anything else (a path, an address) is not copied blindly.
        if not _PLAIN_NAME.match(name):
            raise PackError(f"{name!r} is not a plain file name")
    return names


def _original_of(performance: Performance, folder: Path) -> str | None:
    """The file name of the performance's original excerpt when there is one to copy, else None.

    The comparison is an extra: a manifest without one, or whose file has gone, still makes a good
    pack entry, and its ``original_url`` is then null. A name that is not a plain file name is refused
    like any other.
    """
    name = performance.original_url
    if name is None:
        return None
    if not _PLAIN_NAME.match(name) or name == "performance.json":
        raise PackError(f"{name!r} is not a plain file name")
    return name if (folder / name).is_file() else None


def _old_folders(out_dir: Path) -> list[Path]:
    """What a previous run of this tool put in ``out_dir``, read from its index. Raises if the folder holds anything else."""
    if not out_dir.exists():
        return []
    if not out_dir.is_dir():
        raise PackError(f"{out_dir} is not a folder")
    entries = sorted(p.name for p in out_dir.iterdir() if p.name != ".DS_Store")
    if not entries:
        return []
    index = out_dir / "index.json"
    try:
        data = json.loads(index.read_text(encoding="utf-8"))
        if data.get("schema") != INDEX_SCHEMA:
            raise ValueError("wrong schema")
        mine = {Path(str(item)).parts[0] for item in data["performances"]}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise PackError(f"{out_dir} is not empty and is not a pack made by this tool; choose another folder or empty it yourself") from None
    others = [name for name in entries if name != "index.json" and name not in mine]
    if others:
        raise PackError(f"{out_dir} holds files this tool did not make ({', '.join(others[:5])}); it is left untouched")
    return [out_dir / name for name in sorted(mine) if (out_dir / name).is_dir()]


def build_pack(performances_dir: Path, out_dir: Path, *, ids: Sequence[str] | None = None, origins: Sequence[str] = DEFAULT_ORIGINS,
               with_samples: bool = False, with_pitch: bool = False) -> PackReport:
    """Copy the chosen performances into ``out_dir`` and write its ``index.json``.

    With ``ids`` the pack holds exactly those performances, and a missing or unacceptable one is an
    error. Without, every performance in ``performances_dir`` that qualifies goes in, and the rest
    are listed in the report with the reason. A pack already in ``out_dir`` is replaced; a folder
    holding anything else is refused.
    """
    performances_dir, out_dir = Path(performances_dir), Path(out_dir)
    report = PackReport(out_dir=out_dir)
    explicit = ids is not None
    wanted = list(dict.fromkeys(ids)) if explicit else sorted(p.name for p in performances_dir.iterdir() if p.is_dir()) if performances_dir.is_dir() else []
    chosen: list[tuple[Performance, Path, list[str], str | None]] = []
    for performance_id in wanted:
        folder = performances_dir / performance_id
        reason: str | None = None
        performance: Performance | None = None
        files: list[str] = []
        original: str | None = None
        try:
            if not _PLAIN_NAME.match(performance_id):
                raise PackError("not a performance id")
            performance = StudioPerformance.from_dict(json.loads((folder / "performance.json").read_text(encoding="utf-8")))
            files = _files_of(performance, with_pitch=with_pitch)
            missing = [name for name in files if not (folder / name).is_file()]
            if missing:
                raise PackError(f"its {', '.join(missing)} is missing")
            original = _original_of(performance, folder)
        except OSError:
            reason = "there is no such finished performance"
        except (ContractError, ValueError, KeyError, TypeError) as exc:
            reason = f"its manifest is not acceptable: {exc}"
        except PackError as exc:
            reason = str(exc)
        if reason is None and performance is not None:
            if performance.origin not in origins:
                reason = f"its origin is {performance.origin!r}, and this pack takes {', '.join(origins)}"
            elif performance.source.kind == "sample" and not with_samples:
                reason = "it is a built-in test tone, which is not for listening (use --with-samples to include it)"
        if reason is not None:
            if explicit:
                raise PackError(f"{performance_id}: {reason}")
            report.skipped.append({"id": performance_id, "reason": reason})
            continue
        chosen.append((performance, folder, files, original))
    if not chosen:
        raise PackError("no performance qualifies, so there is nothing to pack" + (f" ({len(report.skipped)} left out)" if report.skipped else ""))

    old = _old_folders(out_dir)              # raises before anything is touched
    chosen.sort(key=lambda item: _order(item[0]))
    out_dir.mkdir(parents=True, exist_ok=True)
    for folder in old:
        shutil.rmtree(folder)
    (out_dir / "index.json").unlink(missing_ok=True)

    listed: list[str] = []
    for performance, folder, files, original in chosen:
        name = _folder_name(performance)
        target = out_dir / name
        target.mkdir()
        size = 0
        for file_name in dict.fromkeys([*files, *([original] if original else [])]):
            shutil.copyfile(folder / file_name, target / file_name)
            size += (target / file_name).stat().st_size
        manifest = performance.to_dict()
        if not with_pitch:
            manifest["pitch_url"] = None
        manifest["original_url"] = original                    # null when there was none to copy
        (target / "performance.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        size += (target / "performance.json").stat().st_size
        listed.append(f"{name}/performance.json")
        report.included.append({"id": performance.id, "folder": name, "persona_id": performance.persona_id, "maqam_id": performance.maqam_id,
                                "origin": performance.origin, "title": performance.source.title, "bytes": size,
                                "original": original is not None})
    (out_dir / "index.json").write_text(json.dumps({"schema": INDEX_SCHEMA, "performances": listed}, indent=1) + "\n", encoding="utf-8")
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m studio.pack", description="Build a demo pack of finished performances for the Stage page.")
    parser.add_argument("--from", dest="source", type=Path, default=None, help="the Studio's performances folder (default: the one in its settings)")
    parser.add_argument("--out", type=Path, required=True, help="the pack's folder; a pack already there is replaced")
    parser.add_argument("--id", dest="ids", action="append", default=None, help="a performance to include (repeat); default: all that qualify")
    parser.add_argument("--origin", dest="origins", action="append", default=None, choices=("live", "cached", "local", "mock"),
                        help=f"an origin to accept (repeat); default: {', '.join(DEFAULT_ORIGINS)}")
    parser.add_argument("--with-samples", action="store_true", help="include the built-in test tones")
    parser.add_argument("--with-pitch", action="store_true", help="copy pitch.json too (the Stage does not read it)")
    args = parser.parse_args(argv)
    source = args.source
    if source is None:
        from .config import Settings
        source = Settings.load().performances_dir
    try:
        report = build_pack(source, args.out, ids=args.ids, origins=tuple(args.origins or DEFAULT_ORIGINS), with_samples=args.with_samples, with_pitch=args.with_pitch)
    except PackError as exc:
        print(f"No pack was written: {exc}", file=sys.stderr)
        return 1
    for item in report.included:
        print(f"  {item['folder']}  [{item['origin']}]  {item['bytes'] / 1024:.0f} KB" + ("" if item["original"] else "  (no original to compare)"))
    for item in report.skipped:
        print(f"  left out {item['id']}: {item['reason']}")
    print(f"{len(report.included)} performances, {report.total_bytes / 1024:.0f} KB, in {report.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
