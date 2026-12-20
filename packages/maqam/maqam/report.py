"""The note-centre report: which notes a vocal holds and how far each lies from a scale's degrees.

Run on a retuned vocal with the maqam it was retuned to, this is the check that the notes landed
where they were meant to. Run on an untouched vocal, it shows the scale the engine believes the
singer is in, which is the first thing to look at when a retune sounds wrong.
"""
from __future__ import annotations

import math

import numpy as np

from anyspeed_contracts import MAQAM_IDS

from . import mapping, notes as notes_mod, pitch as pitch_mod, specs, tonic as tonic_mod

__all__ = ["format_report", "note_report"]

SCHEMA = "anyspeed.maqam.report/1"
_HOP_S = 0.005


def note_report(vocal, sample_rate: int, *, tonic_hz: float | None = None, maqam_id: str | None = None,
                flavour: str = specs.DEFAULT_FLAVOUR, within_cents: float = 15.0) -> dict:
    """Measure a vocal's notes against a scale.

    The scale is ``maqam_id`` in ``flavour`` when given, otherwise the mode the engine detects
    (major, minor or a maqam, with nominal degrees). The tonic is ``tonic_hz`` when given,
    otherwise detected."""
    track = pitch_mod.estimate(vocal, sample_rate, hop_s=_HOP_S)
    curve = notes_mod.cents_curve(track)
    segments = notes_mod.find_segments(curve, _HOP_S)
    if not segments:
        return {"schema": SCHEMA, "duration_s": len(np.atleast_1d(vocal)) / sample_rate, "notes": [], "tonic_hz": tonic_hz,
                "tonic_detected": False, "mode": None, "scale": None, "within_cents": within_cents, "within": None,
                "message": "No note held still long enough to be measured."}
    estimate = tonic_mod.analyse(track, segments=segments, tonic_hz=tonic_hz)
    if maqam_id is not None:
        if maqam_id not in MAQAM_IDS:
            raise ValueError(f"unknown maqam {maqam_id!r}; known: {', '.join(MAQAM_IDS)}")
        spec = specs.get_maqam(maqam_id, flavour)
        scale = specs.SourceMode(maqam_id, spec.degrees_cents)
        scale_name = f"{spec.name} ({spec.flavour})"
    else:
        scale = specs.source_modes()[estimate.mode]
        scale_name = estimate.mode
    offset = 1200.0 * math.log2(estimate.tonic_hz / notes_mod.REF_HZ)
    rows = []
    for seg in segments:
        above = seg.centre - offset
        a = mapping.assign(above, scale)
        rows.append({"start_s": round(seg.start * _HOP_S, 3), "end_s": round(seg.end * _HOP_S, 3),
                     "f0_hz": round(notes_mod.REF_HZ * 2.0 ** (seg.centre / 1200.0), 2), "cents": round(above, 1),
                     "degree": a.degree, "octave": a.octave, "degree_cents": round(above - a.deviation, 1),
                     "deviation_cents": round(a.deviation, 1), "within": abs(a.deviation) <= within_cents})
    deviations = np.array([r["deviation_cents"] for r in rows])
    return {"schema": SCHEMA, "duration_s": round(len(np.atleast_1d(vocal)) / sample_rate, 3),
            "tonic_hz": round(estimate.tonic_hz, 3), "tonic_detected": tonic_hz is None, "mode": estimate.mode,
            "tonic_margin": round(estimate.margin, 3), "scale": scale_name, "scale_cents": list(scale.degrees_cents),
            "within_cents": within_cents, "within": float(np.mean(np.abs(deviations) <= within_cents)),
            "median_abs_deviation_cents": float(np.median(np.abs(deviations))), "notes": rows}


def format_report(report: dict) -> str:
    """The report as a table for a terminal."""
    if not report["notes"]:
        return report.get("message", "No notes.")
    how = "detected" if report["tonic_detected"] else "given"
    lines = [f"Tonic {report['tonic_hz']:.2f} Hz ({how}); detected mode: {report['mode']}; measured against: {report['scale']}",
             f"Scale degrees (cents above the tonic): {' '.join(f'{c:g}' for c in report['scale_cents'])}",
             "",
             "  start    end      Hz    cents  degree  at    off"]
    for r in report["notes"]:
        name = f"{r['degree'] + 1}" + ("" if r["octave"] == 0 else f"{r['octave']:+d}o")
        mark = "" if r["within"] else "   <-- outside"
        lines.append(f"{r['start_s']:7.2f} {r['end_s']:7.2f} {r['f0_hz']:7.2f} {r['cents']:8.1f}  {name:>5s} {r['degree_cents']:7.1f} "
                     f"{r['deviation_cents']:+6.1f}{mark}")
    lines += ["",
              f"{len(report['notes'])} notes; {100 * report['within']:.0f}% within {report['within_cents']:g} cents of a degree; "
              f"median distance {report['median_abs_deviation_cents']:.1f} cents."]
    return "\n".join(lines)
