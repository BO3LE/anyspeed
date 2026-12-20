"""Command line of the maqam engine.

    python -m maqam list [--flavour egyptian]
    python -m maqam demo --out demo.wav                       # a synthesised vocal to try things on
    python -m maqam retune in.wav --maqam rast --out out.wav [--tonic-hz 146.8 | --tonic D] [--flavour egyptian] [--drone drone.wav]
    python -m maqam report out.wav [--maqam rast] [--tonic-hz 146.8]
"""
from __future__ import annotations

import argparse
import json
import sys

import numpy as np

from anyspeed_contracts import MAQAM_IDS

from . import engine, report as report_mod, specs, synth
from .drone import drone as make_drone
from .tonic import parse_tonic


def _read(path: str) -> tuple[np.ndarray, int]:
    import soundfile as sf

    audio, rate = sf.read(path, dtype="float32", always_2d=True)
    return audio.mean(axis=1), int(rate)


def _write(path: str, audio: np.ndarray, rate: int, *, float32: bool = False) -> None:
    import soundfile as sf

    sf.write(path, np.clip(audio, -1.0, 1.0), rate, subtype="FLOAT" if float32 else "PCM_16")


def _tonic(text: str) -> float:
    try:
        return parse_tonic(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _list(args: argparse.Namespace) -> int:
    rows = specs.list_maqamat(args.flavour)
    if args.json:
        print(json.dumps({"maqamat": [m.to_dict() for m in rows]}, indent=2))
        return 0
    print(f"Flavour {args.flavour!r}: {specs.flavours()[args.flavour]}\n")
    for m in rows:
        note = "" if m.flavour == args.flavour else f"   [from {m.flavour!r}]"
        print(f"{m.id:9s} {' '.join(f'{c:g}' for c in m.degrees_cents):38s} backing: {m.backing}{note}")
        print(f"          source: {specs.source_of(m.id, args.flavour)}")
    print("\nFlavours: " + ", ".join(specs.flavours()))
    return 0


def _demo(args: argparse.Namespace) -> int:
    audio, truth = synth.render_melody(args.melody, args.tonic_hz, args.sample_rate, voice=args.voice, tempo_bpm=args.tempo, seed=args.seed)
    _write(args.out, audio, args.sample_rate)
    print(f"Wrote {args.out}: {len(audio) / args.sample_rate:.1f} s, a synthesised {args.voice} voice singing the test melody "
          f"{args.melody!r} in {truth.mode} on a tonic of {args.tonic_hz:g} Hz ({len(truth.notes)} notes).")
    return 0


def _retune(args: argparse.Namespace) -> int:
    audio, rate = _read(args.input)
    result = engine.retune(audio, rate, args.maqam, tonic_hz=args.tonic_hz, flavour=args.flavour)
    _write(args.out, result.audio, result.sample_rate, float32=args.float32)
    spec = specs.get_maqam(args.maqam, args.flavour)
    how = "detected" if result.tonic_detected else "given"
    print(f"Wrote {args.out}: {spec.name} ({spec.flavour}) on a tonic of {result.tonic_hz:.2f} Hz ({how}); source scale: {result.source_mode}.")
    if result.within_15_cents is not None:
        print(f"{len(result.notes_after)} notes measured in the result; {100 * result.within_15_cents:.0f}% within 15 cents of their degree.")
    for w in result.warnings:
        print(f"note: {w}")
    if args.drone:
        d = make_drone(result.tonic_hz, len(result.audio) / rate, rate, maqam=spec)
        _write(args.drone, d, rate, float32=args.float32)
        print(f"Wrote {args.drone}: tonic-and-fifth drone, not mixed with the vocal.")
    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump({"maqam": spec.to_dict(), "tonic_hz": result.tonic_hz, "tonic_detected": result.tonic_detected,
                       "source_mode": result.source_mode, "within_15_cents": result.within_15_cents, "warnings": result.warnings,
                       "notes_before": [n.to_dict() for n in result.notes_before], "notes_after": [n.to_dict() for n in result.notes_after]},
                      fh, indent=2)
        print(f"Wrote {args.report}.")
    return 0


def _report(args: argparse.Namespace) -> int:
    audio, rate = _read(args.input)
    rep = report_mod.note_report(audio, rate, tonic_hz=args.tonic_hz, maqam_id=args.maqam, flavour=args.flavour)
    print(json.dumps(rep, indent=2) if args.json else report_mod.format_report(rep))
    return 0


def build_parser() -> argparse.ArgumentParser:
    flavours = tuple(specs.flavours())
    parser = argparse.ArgumentParser(prog="python -m maqam", description="Recolour a sung melody to the intervals of an Arabic maqam.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("list", help="the maqamat and their interval tables")
    p.add_argument("--flavour", default=specs.DEFAULT_FLAVOUR, choices=flavours)
    p.add_argument("--json", action="store_true")
    p.set_defaults(run=_list)

    p = sub.add_parser("demo", help="write a synthesised test vocal")
    p.add_argument("--out", required=True)
    p.add_argument("--melody", default="arch", choices=tuple(synth.MELODIES))
    p.add_argument("--voice", default="tenor", choices=tuple(synth.VOICES))
    p.add_argument("--tonic-hz", type=float, default=146.83)
    p.add_argument("--tempo", type=float, default=100.0)
    p.add_argument("--sample-rate", type=int, default=44100)
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(run=_demo)

    p = sub.add_parser("retune", help="recolour a vocal to a maqam")
    p.add_argument("input")
    p.add_argument("--maqam", required=True, choices=MAQAM_IDS)
    p.add_argument("--out", required=True)
    p.add_argument("--tonic-hz", "--tonic", dest="tonic_hz", type=_tonic, default=None,
                   help="the tonic, if the detected one is wrong: Hz or a note name such as D or Eb (any octave)")
    p.add_argument("--flavour", default=specs.DEFAULT_FLAVOUR, choices=flavours)
    p.add_argument("--drone", default=None, help="also write a tonic-and-fifth drone to this file")
    p.add_argument("--report", default=None, help="also write the notes before and after to this JSON file")
    p.add_argument("--float32", action="store_true", help="write 32-bit float WAV instead of 16-bit")
    p.set_defaults(run=_retune)

    p = sub.add_parser("report", help="print a vocal's note centres against a scale")
    p.add_argument("input")
    p.add_argument("--maqam", default=None, choices=MAQAM_IDS, help="measure against this maqam instead of the detected mode")
    p.add_argument("--tonic-hz", "--tonic", dest="tonic_hz", type=_tonic, default=None)
    p.add_argument("--flavour", default=specs.DEFAULT_FLAVOUR, choices=flavours)
    p.add_argument("--json", action="store_true")
    p.set_defaults(run=_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
