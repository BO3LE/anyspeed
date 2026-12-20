#!/usr/bin/env python
"""The fuller evaluation of the maqam engine, on vocals synthesised here so that every note is known.

    python scripts/evaluate.py                 # everything, in one process
    python scripts/evaluate.py --jobs 4        # the same on four cores
    python scripts/evaluate.py --quick         # a small subset (under a minute) into results/quick.*

Writes ``results/evaluation.json`` (every row) and ``results/evaluation.md`` (the tables that
docs/MAQAM_ENGINE.md quotes). Every score is measured from outside the engine: the retuned audio's
pitch is read again with YIN, at the times the test voice was told to sing each note
(``maqam.checks``). Each process is held to one thread.

Run it only when the machine is free (docs/STUDIO_CONTRACT.md, section 8); ``--quick`` is the form
that is safe beside another job.
"""
from __future__ import annotations

import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_name] = "1"

import argparse
import dataclasses
import json
import math
import multiprocessing
import platform
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "contracts"))

import numpy as np  # noqa: E402

import maqam  # noqa: E402
from anyspeed_contracts import MAQAM_IDS  # noqa: E402
from maqam import checks, engine, notes, pitch, resynth, specs, synth, tonic  # noqa: E402

RATE = 44100                 # the rate the Studio passes vocals at (VOCAL_SAMPLE_RATE)
TEMPO = 120.0                # the four acceptance vocals last 12 to 15 s at this tempo
SCHEMA = "anyspeed.maqam.evaluation/1"

# The four acceptance vocals, the same melodies, voices and keys as tests/conftest.py.
ACCEPTANCE = {
    "arch": ("arch", "tenor", 146.83),
    "lament": ("lament", "alto", 204.0),
    "call": ("call", "soprano", 270.0),
    "sway": ("sway", "bass", 98.0),
}
VOICE_TONICS = {"bass": (98.0, 110.0), "tenor": (130.81, 155.0), "alto": (196.0, 226.0), "soprano": (261.63, 300.0)}
SHORT_S, LONG_S = 0.15, 0.30          # note-length classes: short < 0.15 s <= medium < 0.30 s <= long


# ------------------------------------------------------------------------------------------ helpers

def _voice(spec):
    """A voice id, or (base id, {field: value}) for a singer with something exaggerated."""
    if isinstance(spec, str):
        return synth.VOICES[spec]
    base, changes = spec
    return dataclasses.replace(synth.VOICES[base], **changes)


def _render(case: dict):
    scale = None
    mode = None
    if case.get("source_maqam"):
        scale = specs.get_maqam(case["source_maqam"]).degrees_cents
        mode = case["source_maqam"]
    return synth.render_melody(case["melody"], case["tonic_hz"], case.get("rate", RATE), voice=_voice(case["voice"]), scale=scale,
                               mode=mode, tempo_bpm=case.get("tempo", TEMPO), seed=case.get("seed", 0))


def _fold(cents: float) -> float:
    return (cents + 600.0) % 1200.0 - 600.0


def _score_row(score: checks.Score) -> dict:
    def share(**kw):
        return score.within(15.0, **kw)

    worst = sorted(score.measured, key=lambda n: -abs(n.error_cents))
    return {
        "notes": len(score.notes), "measured": len(score.measured),
        "within_15": score.within(15.0), "within_25": score.within(25.0), "median_abs_cents": score.median_abs_error,
        "short": {"n": score.count(max_dur_s=SHORT_S), "within_15": share(max_dur_s=SHORT_S)},
        "medium": {"n": score.count(min_dur_s=SHORT_S, max_dur_s=LONG_S), "within_15": share(min_dur_s=SHORT_S, max_dur_s=LONG_S)},
        "long": {"n": score.count(min_dur_s=LONG_S), "within_15": share(min_dur_s=LONG_S)},
        "misses": [{"note": n.index, "start_s": round(n.start_s, 3), "dur_s": round(n.dur_s, 3), "error_cents": round(n.error_cents, 1)}
                   for n in worst if abs(n.error_cents) > 15.0][:8],
    }


def _tonic_row(estimate: tonic.TonicEstimate, truth: synth.Truth) -> dict:
    err = 1200.0 * math.log2(estimate.tonic_hz / truth.tonic_hz)
    return {"true_tonic_hz": truth.tonic_hz, "tonic_hz": round(estimate.tonic_hz, 2), "tonic_error_cents": round(_fold(err), 1),
            "octave_error": int(round((err - _fold(err)) / 1200.0)), "true_mode": truth.mode, "mode": estimate.mode,
            "score": round(estimate.score, 3), "margin": round(estimate.margin, 3), "confident": estimate.confident,
            "pitch_class_right": abs(_fold(err)) <= 25.0, "octave_right": abs(err) <= 25.0, "mode_right": estimate.mode == truth.mode}


# ------------------------------------------------------------------------------------------ jobs

def job_tracker(case: dict) -> dict:
    audio, truth = _render(case)
    return {"vocal": truth.name, "seconds": round(len(audio) / truth.sample_rate, 2),
            "world": checks.tracker_error(audio, truth, method="world"), "yin": checks.tracker_error(audio, truth, method="yin")}


def job_tonic(case: dict) -> dict:
    audio, truth = _render(case)
    rate = truth.sample_rate
    estimate = tonic.analyse(maqam.extract_pitch(audio, rate))
    return {"vocal": truth.name, "melody": case["melody"], "voice": truth.voice.id, **_tonic_row(estimate, truth)}


def job_retune(case: dict) -> dict:
    """One vocal, analysed once, recoloured to every (maqam, flavour) in ``case['targets']``."""
    audio, truth = _render(case)
    rate = truth.sample_rate
    rng = np.random.default_rng(case.get("seed", 0) + 1000)
    given = audio
    if case.get("snr_db") is not None:
        level = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2))) * 10.0 ** (-case["snr_db"] / 20.0)
        given = np.clip(audio + level * rng.standard_normal(len(audio)), -1.0, 1.0).astype(np.float32)
    tonic_hz = None
    if case.get("tonic") == "given":
        tonic_hz = truth.tonic_hz
    elif isinstance(case.get("tonic"), (int, float)):                 # a tonic this many cents away from the true one
        tonic_hz = truth.tonic_hz * 2.0 ** (case["tonic"] / 1200.0)
    t0 = time.perf_counter()
    analysis = engine.analyse(given, rate, tonic_hz=tonic_hz, source_mode=case.get("source_mode"))
    t_analyse = time.perf_counter() - t0
    out = {"case": case["name"], "vocal": truth.name, "seconds": round(len(audio) / rate, 2), "rate": rate,
           "tonic_given": tonic_hz is not None, "analyse_s": round(t_analyse, 2),
           "segments": len(analysis.segments), "true_notes": len(truth.notes), **_tonic_row(analysis.tonic, truth), "targets": []}
    source = checks.score_against_truth(audio, rate, truth, list(truth.centres_cents))
    out["measuring_itself"] = {"within_15": source.within(15.0), "median_abs_cents": source.median_abs_error}
    before = None
    if case.get("vibrato"):
        before = notes.cents_curve(pitch.estimate(given, rate, hop_s=resynth.FRAME_S, method="world"))
    for maqam_id, flavour in case["targets"]:
        spec = specs.get_maqam(maqam_id, flavour)
        t0 = time.perf_counter()
        result = engine.apply(analysis, maqam_id, flavour=flavour)
        t_apply = time.perf_counter() - t0
        score = checks.score_against_truth(result.audio, rate, truth, checks.truth_targets(truth, spec))
        row = {"maqam": maqam_id, "flavour": flavour, "apply_s": round(t_apply, 2), **_score_row(score),
               "self_report_within_15": result.within_15_cents, "length_exact": len(result.audio) == len(audio),
               "peak": round(float(np.max(np.abs(result.audio))), 3), "untouched": bool(np.array_equal(result.audio, analysis.original)),
               "warnings": [w for w in result.warnings if not w.startswith("Tonic detected")]}
        if before is not None:
            after = notes.cents_curve(pitch.estimate(result.audio, rate, hop_s=resynth.FRAME_S, method="world"))
            row["vibrato"] = checks.deviation_match(before, after, analysis.segments)
        out["targets"].append(row)
    return out


def job_formants(case: dict) -> dict:
    rate = case.get("rate", RATE)
    audio, _, formants = synth.steady_vowel(case["f0_hz"], rate, vowel=case["vowel"], voice=case["voice"], dur_s=1.5, seed=5)

    def median_f0(x):
        f = np.array(pitch.estimate(x, rate, method="yin").f0_hz)
        return float(np.median(f[f > 0]))

    f_before = median_f0(audio)
    identity = checks.envelope_shift_cents(audio, resynth.shift_pitch(audio, rate, 0.0), rate)
    out = {"voice": case["voice"], "vowel": case["vowel"], "f0_hz": case["f0_hz"], "rate": rate,
           "formants_hz": [round(f) for f in formants], "resynthesis_alone": identity, "moves": []}
    for cents in case["cents"]:
        moved = resynth.shift_pitch(audio, rate, cents)
        # The control: the same vowel sung at the new pitch by the synthesiser. Its formants are where they were by
        # construction, so whatever the measure reads on it is the measure's own error for this vowel at this pitch.
        control, _, _ = synth.steady_vowel(case["f0_hz"] * 2.0 ** (cents / 1200.0), rate, vowel=case["vowel"], voice=case["voice"], dur_s=1.5, seed=5)
        out["moves"].append({"asked_cents": cents, "pitch_moved_cents": round(1200.0 * math.log2(median_f0(moved) / f_before), 1),
                             "world": checks.envelope_shift_cents(audio, moved, rate),
                             "control": checks.envelope_shift_cents(audio, control, rate),
                             "resampling": checks.envelope_shift_cents(audio, resynth.naive_shift(audio, rate, cents), rate)})
    return out


CONTROL_LIMIT_CENTS = 20.0   # the measure is trusted on a row only if it reads the control within this
RESAMPLING_SEEN = 0.5        # and reads at least this share of the move on the resampled version


def _readable(move: dict) -> bool:
    """Whether the envelope measure gets both known answers right on this row: no shift on the control,
    whose formants did not move, and a shift on the resampled version, whose formants did."""
    seen = move["resampling"]["shift_cents"] * (1.0 if move["asked_cents"] > 0 else -1.0)
    return abs(move["control"]["shift_cents"]) <= CONTROL_LIMIT_CENTS and seen >= RESAMPLING_SEEN * abs(move["asked_cents"])


def job_timing(case: dict) -> dict:
    audio, truth = _render(case)
    rate = truth.sample_rate
    t0 = time.perf_counter()
    track = maqam.extract_pitch(audio, rate)
    t_pitch = time.perf_counter() - t0
    t0 = time.perf_counter()
    analysis = engine.analyse(audio, rate)
    t_analyse = time.perf_counter() - t0
    t0 = time.perf_counter()
    engine.apply(analysis, "rast")
    t_apply = time.perf_counter() - t0
    t0 = time.perf_counter()
    maqam.retune(audio, rate, "rast", pitch=track)
    t_retune_with_track = time.perf_counter() - t0
    held_mb = (analysis.frames.envelope.nbytes + analysis.frames.aperiodicity.nbytes + analysis.original.nbytes) / 1e6
    return {"vocal": truth.name, "rate": rate, "seconds": round(len(audio) / rate, 2), "extract_pitch_s": round(t_pitch, 2),
            "analyse_s": round(t_analyse, 2), "apply_s": round(t_apply, 2), "retune_with_track_s": round(t_retune_with_track, 2),
            "analysis_mb": round(held_mb, 1)}


JOBS = {"tracker": job_tracker, "tonic": job_tonic, "retune": job_retune, "formants": job_formants, "timing": job_timing}


def _run(item):
    section, kind, case = item
    t0 = time.perf_counter()
    try:
        row = JOBS[kind](case)
    except Exception as exc:                             # say which job it was; the run still stops
        raise RuntimeError(f"job failed in section {section!r}: {case!r}") from exc
    row["job_s"] = round(time.perf_counter() - t0, 2)
    return section, row


# ------------------------------------------------------------------------------------------ the plan

def plan(quick: bool) -> list[tuple[str, str, dict]]:
    items: list[tuple[str, str, dict]] = []
    nominal = [(m, "nominal") for m in MAQAM_IDS]

    def acceptance_case(name, seed_shift=0, **extra):
        melody, voice, tonic_hz = ACCEPTANCE[name]
        return {"name": name, "melody": melody, "voice": voice, "tonic_hz": tonic_hz, "seed": 11 + list(ACCEPTANCE).index(name) + seed_shift, **extra}

    if quick:
        small = {"rate": 16000, "tempo": 200.0}
        items.append(("tracker", "tracker", {**acceptance_case("lament"), **small}))
        for name in ACCEPTANCE:
            items.append(("tonic", "tonic", {**acceptance_case(name), **small}))
        items.append(("tonic", "tonic", {"melody": "open", "voice": "tenor", "tonic_hz": 155.0, **small}))
        # the acceptance check itself, at a low rate and a quick tempo so that it fits beside another job
        for name in ACCEPTANCE:
            items.append(("acceptance", "retune", {**acceptance_case(name), **small, "targets": nominal, "vibrato": name == "arch"}))
        items.append(("flavours", "retune", {**acceptance_case("arch"), **small, "targets": [("rast", "egyptian")]}))
        items.append(("hard", "retune", {"name": "melisma at 140 bpm", "melody": "melisma", "voice": "alto", "tonic_hz": 220.0,
                                         "rate": 16000, "tempo": 140.0, "targets": [("hijaz", "nominal")]}))
        items.append(("formants", "formants", {"voice": "tenor", "vowel": "a", "f0_hz": 155.0, "rate": 16000, "cents": (-150.0, 150.0)}))
        items.append(("timing", "timing", {**acceptance_case("call"), **small}))
        return items

    # 1. the pitch trackers against the pitch the voice really had
    for name in ACCEPTANCE:
        items.append(("tracker", "tracker", acceptance_case(name)))

    # 2. tonic detection: every melody, every voice, two keys each, and melodies sung in each maqam
    seed = 100
    for melody in synth.MELODIES:
        for voice, tonics in VOICE_TONICS.items():
            for tonic_hz in tonics:
                seed += 1
                items.append(("tonic", "tonic", {"melody": melody, "voice": voice, "tonic_hz": tonic_hz, "rate": 16000, "seed": seed}))
    for source in MAQAM_IDS:
        for melody, voice, tonic_hz in (("arch", "tenor", 146.83), ("lament", "alto", 204.0), ("sway", "bass", 98.0), ("call", "soprano", 270.0)):
            seed += 1
            items.append(("tonic_maqam", "tonic", {"melody": melody, "voice": voice, "tonic_hz": tonic_hz, "rate": 16000, "seed": seed,
                                                    "source_maqam": source}))

    # 3. the acceptance check: four vocals x five maqamat, tonic detected, 44.1 kHz
    for name in ACCEPTANCE:
        items.append(("acceptance", "retune", {**acceptance_case(name), "targets": nominal, "vibrato": True}))
    #    the same with the tonic given, as the Studio does once the user has corrected it
    for name in ACCEPTANCE:
        items.append(("acceptance_tonic_given", "retune", {**acceptance_case(name), "tonic": "given", "targets": nominal}))
    #    and a second take of each vocal (another seed: other intonation errors, drift and breath)
    for name in ACCEPTANCE:
        items.append(("acceptance_second_take", "retune", {**acceptance_case(name, seed_shift=40), "targets": nominal}))

    # 4. the regional flavours land on their own tables
    regional = [(m, f) for f in ("egyptian", "syrian", "early-20c") for m in MAQAM_IDS if specs.get_maqam(m, f).flavour == f]
    for name in ("arch", "lament"):
        items.append(("flavours", "retune", {**acceptance_case(name), "targets": regional}))

    # 5. hard cases, each named
    some = [("rast", "nominal"), ("hijaz", "nominal"), ("saba", "nominal")]
    for tempo in (100.0, 140.0, 180.0):
        items.append(("hard", "retune", {"name": f"melisma at {tempo:.0f} bpm", "melody": "melisma", "voice": "alto", "tonic_hz": 220.0,
                                         "tempo": tempo, "seed": 21, "targets": some}))
    items.append(("hard", "retune", {"name": "wide vibrato (80 cents at 5 Hz)", "melody": "lament", "voice": ("tenor", {"vibrato_cents": 80.0, "vibrato_hz": 5.0}),
                                     "tonic_hz": 155.0, "seed": 22, "targets": some, "vibrato": True}))
    items.append(("hard", "retune", {"name": "slow wide vibrato (60 cents at 4 Hz)", "melody": "arch", "voice": ("alto", {"vibrato_cents": 60.0, "vibrato_hz": 4.0}),
                                     "tonic_hz": 196.0, "seed": 23, "targets": some, "vibrato": True}))
    items.append(("hard", "retune", {"name": "out-of-tune singer (25-cent errors)", "melody": "arch", "voice": ("tenor", {"intonation_cents": 25.0}),
                                     "tonic_hz": 146.83, "seed": 24, "targets": some}))
    items.append(("hard", "retune", {"name": "badly out-of-tune singer (40-cent errors)", "melody": "lament", "voice": ("alto", {"intonation_cents": 40.0}),
                                     "tonic_hz": 204.0, "seed": 25, "targets": some}))
    items.append(("hard", "retune", {"name": "slow glides (180 ms)", "melody": "sway", "voice": ("tenor", {"glide_s": 0.18}),
                                     "tonic_hz": 130.81, "seed": 26, "targets": some}))
    items.append(("hard", "retune", {"name": "melody that ends on the fifth, tonic detected", "melody": "open", "voice": "tenor", "tonic_hz": 155.0,
                                     "seed": 27, "targets": some}))
    items.append(("hard", "retune", {"name": "melody that ends on the fifth, tonic given", "melody": "open", "voice": "tenor", "tonic_hz": 155.0,
                                     "seed": 27, "tonic": "given", "targets": some}))
    for snr in (30.0, 20.0, 10.0):
        items.append(("hard", "retune", {"name": f"white noise added at {snr:.0f} dB SNR", "melody": "call", "voice": "soprano", "tonic_hz": 270.0,
                                         "seed": 28, "snr_db": snr, "targets": some}))
    for off in (50.0, 100.0, 200.0):
        items.append(("hard", "retune", {"name": f"tonic given {off:.0f} cents too high", "melody": "sway", "voice": "bass", "tonic_hz": 98.0,
                                         "seed": 29, "tonic": off, "targets": some}))
    for rate in (8000, 16000, 22050, 48000):
        items.append(("hard", "retune", {"name": f"sample rate {rate} Hz", "melody": "sway", "voice": "alto", "tonic_hz": 196.0, "rate": rate,
                                         "seed": 30, "targets": some}))

    # 6. a vocal already in one maqam, recoloured to the others
    for source, melody, voice, tonic_hz in (("rast", "arch", "tenor", 146.83), ("bayati", "lament", "alto", 204.0), ("saba", "sway", "bass", 98.0),
                                            ("hijaz", "call", "soprano", 270.0), ("nahawand", "lament", "tenor", 155.0)):
        others = [(m, "nominal") for m in MAQAM_IDS if m != source]
        items.append(("maqam_source", "retune", {"name": f"{source} source, tonic detected", "melody": melody, "voice": voice, "tonic_hz": tonic_hz,
                                                 "source_maqam": source, "seed": 31, "targets": others}))
        items.append(("maqam_source", "retune", {"name": f"{source} source, tonic and mode given", "melody": melody, "voice": voice, "tonic_hz": tonic_hz,
                                                 "source_maqam": source, "seed": 31, "tonic": "given", "source_mode": source, "targets": others}))

    # 7. formants: every voice and vowel, moved 50 and 150 cents each way
    for voice, f0 in (("bass", 98.0), ("tenor", 155.0), ("alto", 233.0), ("soprano", 349.0)):
        for vowel in "aeiou":
            items.append(("formants", "formants", {"voice": voice, "vowel": vowel, "f0_hz": f0, "cents": (-150.0, -50.0, 50.0, 150.0)}))

    # 8. how long it takes
    for name in ACCEPTANCE:
        items.append(("timing", "timing", acceptance_case(name)))
    return items


# ------------------------------------------------------------------------------------------ the report

def _pct(x) -> str:
    return "–" if x is None else f"{100.0 * x:.0f}%"


def _num(x, digits=1) -> str:
    return "–" if x is None or (isinstance(x, float) and not math.isfinite(x)) else f"{x:.{digits}f}"


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"] + ["| " + " | ".join(r) + " |" for r in rows] + [""]


def _retune_table(rows: list[dict]) -> list[str]:
    body = []
    for r in rows:
        for t in r["targets"]:
            miss = ", ".join(f"note {m['note']} ({m['dur_s']:.2f} s) {m['error_cents']:+.0f}" for m in t["misses"][:4]) or "none"
            tonic_txt = "given" if r["tonic_given"] else f"{r['tonic_error_cents']:+.0f} c, {r['mode']}"
            body.append([r["case"], r["vocal"], tonic_txt, f"{t['maqam']} ({t['flavour']})", f"{t['measured']}/{t['notes']}", _pct(t["within_15"]),
                         _pct(t["self_report_within_15"]), _num(t["median_abs_cents"]), miss])
    return _table(["case", "vocal", "tonic (error, mode)", "target", "notes measured", "within 15 c (measured from outside)",
                   "within 15 c (engine's own report)", "median error (c)", "notes off by more than 15 c"], body)


def _all_targets(rows: list[dict]) -> list[tuple[dict, dict]]:
    return [(r, t) for r in rows for t in r["targets"]]


def write_markdown(data: dict) -> str:
    s = data["sections"]
    meta = data["meta"]
    out = ["# Maqam engine: measured results", "",
           f"Written by `scripts/evaluate.py{' --quick' if meta['quick'] else ''}` on {meta['finished']}; do not edit by hand.", "",
           f"- commit `{meta['commit']}`, Python {meta['python']}, NumPy {meta['numpy']}, SciPy {meta['scipy']}, pyworld {meta['pyworld']}",
           f"- {meta['platform']}; {meta['jobs']} process(es), one thread each; {meta['elapsed_s']:.0f} s in all",
           "- every vocal is synthesised by `maqam.synth` (a glottal pulse through vowel formants, with vibrato, glides, drift and "
           "intonation error), so each note's time and pitch are known exactly; no recording of a person is used",
           "- 'within 15 c' is the share of sung notes whose centre, read from the retuned audio with YIN over the time the note was "
           "really held, lies within 15 cents of the target maqam's degree", ""]

    if s.get("acceptance"):
        out += ["## 1. Acceptance: four vocals on each maqam", "",
                f"Vocals at {RATE} Hz and {TEMPO:.0f} beats a minute, tonic detected, nominal tables. The bar is 80% of note centres within 15 cents."
                if not meta["quick"] else "Quick subset: the same four vocals at 16000 Hz and 200 beats a minute (5 to 9 s each), tonic detected, "
                "nominal tables. The bar is 80% of note centres within 15 cents.", ""]
        cells = {(r["case"], t["maqam"]): t for r, t in _all_targets(s["acceptance"])}
        names = [r["case"] for r in s["acceptance"]]
        head = ["maqam"] + [f"{n} ({next(r['vocal'] for r in s['acceptance'] if r['case'] == n)})" for n in names] + ["all four at 80% or more"]
        body = []
        for m in MAQAM_IDS:
            got = [cells.get((n, m)) for n in names]
            if not any(got):
                continue
            ok = all(g is not None and g["within_15"] is not None and g["within_15"] >= 0.8 for g in got)
            body.append([m] + [("–" if g is None else f"{_pct(g['within_15'])} ({g['measured']}/{g['notes']} notes)") for g in got] + ["yes" if ok else "NO"])
        out += _table(head, body)
        out += ["Each row of the same run in full:", ""] + _retune_table(s["acceptance"])
        vib = [(r, t) for r, t in _all_targets(s["acceptance"]) if t.get("vibrato") and t["vibrato"]["correlation"] is not None]
        if vib:
            out += ["Vibrato and ornament kept (movement inside each note, before against after, both read with the WORLD tracker):", ""]
            out += _table(["vocal", "target", "correlation", "extent after / before", "rms difference (c)"],
                          [[r["vocal"], t["maqam"], _num(t["vibrato"]["correlation"], 3), _num(t["vibrato"]["extent_ratio"], 3),
                            _num(t["vibrato"]["rms_difference_cents"])] for r, t in vib])
        probe = [r["measuring_itself"] for r in s["acceptance"]]
        out += ["How exact the measuring is: the untouched vocals scored against the centres that were really sung give "
                + ", ".join(f"{_pct(p['within_15'])} within 15 c (median {_num(p['median_abs_cents'])} c)" for p in probe) + ".", ""]

    for key, title, text in (
            ("acceptance_tonic_given", "## 2. The same with the tonic given", "The four vocals again, with `tonic_hz` passed in."),
            ("acceptance_second_take", "## 3. A second take of each vocal", "Another random seed: other intonation errors, drift and breath noise."),
            ("flavours", "## 4. Regional flavours", "Each result is scored against its own flavour's table."),
            ("hard", "## 5. Hard cases", "Named cases outside the acceptance set. Low scores here are the engine's limits, not test failures."),
            ("maqam_source", "## 6. A vocal already in a maqam", "Melodies sung on one maqam's nominal degrees and recoloured to the other four.")):
        if s.get(key):
            out += [title, "", text, ""] + _retune_table(s[key])
            if key == "hard":
                rows = [(r, t) for r, t in _all_targets(s[key]) if r["case"].startswith("melisma")]
                if rows:
                    out += ["Melisma by note length (short: under 0.15 s; medium: 0.15 to 0.30 s; long: 0.30 s or more):", ""]
                    out += _table(["case", "target", "short notes", "medium notes", "long notes"],
                                  [[r["case"], t["maqam"]] + [f"{_pct(t[k]['within_15'])} of {t[k]['n']}" for k in ("short", "medium", "long")]
                                   for r, t in rows])
                warned = [(r, t) for r, t in _all_targets(s[key]) if t["warnings"]]
                if warned:
                    out += ["Warnings the engine raised in these cases:", ""]
                    seen = set()
                    for r, t in warned:
                        for w in t["warnings"]:
                            if (r["case"], w) not in seen:
                                seen.add((r["case"], w))
                                out.append(f"- **{r['case']}**: {w}")
                    out.append("")

    for key, title in (("tonic", "## 7. Tonic detection: major and minor melodies"), ("tonic_maqam", "## 8. Tonic detection: melodies sung in a maqam")):
        rows = s.get(key)
        if not rows:
            continue
        n = len(rows)
        pc = sum(r["pitch_class_right"] for r in rows)
        octv = sum(r["octave_right"] for r in rows)
        mode = sum(r["mode_right"] for r in rows)
        out += [title, "",
                f"{n} vocals. Tonic on the right note (within 25 cents, any octave): **{pc}/{n}**. Right octave as well: {octv}/{n}. "
                f"Source scale named correctly: {mode}/{n}. Median size of the tonic error where the note is right: "
                f"{_num(float(np.median([abs(r['tonic_error_cents']) for r in rows if r['pitch_class_right']])) if pc else None)} cents.", ""]
        by = {}
        for r in rows:
            by.setdefault(r["melody"] if key == "tonic" else r["true_mode"], []).append(r)
        out += _table(["melody" if key == "tonic" else "sung in", "vocals", "tonic right", "octave right", "scale named right", "flagged uncertain"],
                      [[k, str(len(v)), str(sum(r["pitch_class_right"] for r in v)), str(sum(r["octave_right"] for r in v)),
                        str(sum(r["mode_right"] for r in v)), str(sum(not r["confident"] for r in v))] for k, v in by.items()])
        wrong = [r for r in rows if not r["pitch_class_right"]]
        if wrong:
            out += ["Vocals whose tonic was put on the wrong note:", ""]
            out += _table(["vocal", "true tonic (Hz)", "detected (Hz)", "error (c)", "true scale", "detected scale", "flagged uncertain"],
                          [[r["vocal"], _num(r["true_tonic_hz"], 2), _num(r["tonic_hz"], 2), _num(r["tonic_error_cents"]), str(r["true_mode"]), r["mode"],
                            "no" if r["confident"] else "yes"] for r in wrong])
        confused = {}
        for r in rows:
            if r["pitch_class_right"] and not r["mode_right"]:
                confused[(r["true_mode"], r["mode"])] = confused.get((r["true_mode"], r["mode"]), 0) + 1
        if confused:
            out += ["Scale named wrongly with the tonic right: " + "; ".join(f"{a} heard as {b} ({c})" for (a, b), c in sorted(confused.items())) + ".", ""]

    if s.get("formants"):
        rows = s["formants"]
        out += ["## 9. Formants", "",
                "One held vowel per row. 'Envelope shift' is how far the spectral envelope slid along the frequency axis against the "
                "untouched vowel (0 means the formants stayed); 'difference' is the rms difference between the two envelopes in dB after "
                "matching their level.", "",
                "Two known answers are measured beside the engine, the same way. The **control** is the same vowel sung at the new pitch by "
                "the synthesiser: its formants did not move, so the right reading is 0. The **resampled** version is a plain speed-change "
                "shift: its formants moved with the pitch, so the right reading is the move itself. An envelope can only be read where the "
                "harmonics are, and when the pitch is close to the first formant there are too few of them. A row is therefore marked "
                f"**readable** only if the measure reads the control within {CONTROL_LIMIT_CENTS:.0f} cents and at least "
                f"{100 * RESAMPLING_SEEN:.0f}% of the move on the resampled version. On the other rows the measure says nothing reliable "
                "about the engine, in either direction.", ""]
        body = []
        for r in rows:
            for m in r["moves"]:
                body.append([r["voice"], r["vowel"], _num(r["f0_hz"], 0), f"{m['asked_cents']:+.0f}", f"{m['pitch_moved_cents']:+.1f}",
                             f"{m['world']['shift_cents']:+.1f}", _num(m["world"]["rms_difference_db"], 2), f"{m['control']['shift_cents']:+.1f}",
                             f"{m['resampling']['shift_cents']:+.1f}", "yes" if _readable(m) else "no"])
        out += _table(["voice", "vowel", "pitch (Hz)", "asked (c)", "pitch moved (c)", "envelope shift, engine (c)", "difference, engine (dB)",
                       "envelope shift, control (c)", "envelope shift, resampled (c)", "readable"], body)
        for size in sorted({abs(m["asked_cents"]) for r in rows for m in r["moves"]}):
            moves = [(r, m) for r in rows for m in r["moves"] if abs(m["asked_cents"]) == size]
            good = [m for _, m in moves if _readable(m)]
            bad = [(r, m) for r, m in moves if not _readable(m)]
            line = f"- moves of {size:.0f} cents: {len(good)} of {len(moves)} rows readable."
            if good:
                world = [abs(m["world"]["shift_cents"]) for m in good]
                diff = [m["world"]["rms_difference_db"] for m in good]
                naive = [abs(m["resampling"]["shift_cents"]) for m in good]
                ctrl = [abs(m["control"]["shift_cents"]) for m in good]
                line += (f" In those, the envelope shift with the engine was median {np.median(world):.1f} c, largest {np.max(world):.1f} c "
                         f"(control: median {np.median(ctrl):.1f} c; resampled: median {np.median(naive):.1f} c), and the difference median "
                         f"{np.median(diff):.2f} dB, largest {np.max(diff):.2f} dB.")
            if bad:
                names: dict[str, int] = {}
                for r, _ in bad:
                    names[f"{r['voice']} '{r['vowel']}'"] = names.get(f"{r['voice']} '{r['vowel']}'", 0) + 1
                ctrl = [abs(m["control"]["shift_cents"]) for _, m in bad]
                world = [abs(m["world"]["shift_cents"]) for _, m in bad]
                line += (f" Not readable: {', '.join(f'{k} ({v})' for k, v in names.items())}; there the control itself read up to "
                         f"{np.max(ctrl):.1f} c and the engine up to {np.max(world):.1f} c.")
            every = [abs(m["world"]["shift_cents"]) for _, m in moves]
            line += f" Over all {len(moves)} rows regardless: engine median {np.median(every):.1f} c, largest {np.max(every):.1f} c."
            out.append(line)
        ident = [r["resynthesis_alone"]["rms_difference_db"] for r in rows]
        ident_shift = [abs(r["resynthesis_alone"]["shift_cents"]) for r in rows]
        out += [f"- resynthesis with no pitch change at all ({len(ident)} cases), which is the vocoder's own colour: difference median "
                f"{np.median(ident):.2f} dB, largest {np.max(ident):.2f} dB; envelope shift median {np.median(ident_shift):.1f} c, largest {np.max(ident_shift):.1f} c", ""]

    if s.get("tracker"):
        out += ["## 10. The pitch trackers", "", "Against the pitch the test voice really had, frame by frame.", ""]
        body = []
        for r in s["tracker"]:
            for m in ("world", "yin"):
                e = r[m]
                body.append([r["vocal"], "Harvest + StoneMask (WORLD)" if m == "world" else "YIN (NumPy)", _num(e["median_abs_cents"], 2), _num(e["p95_abs_cents"]),
                             _pct(e["within_5_cents"]), f"{100 * e['gross_over_50_cents']:.2f}%", _pct(e["voiced_found"])])
        out += _table(["vocal", "tracker", "median error (c)", "95th percentile (c)", "frames within 5 c", "frames off by more than 50 c", "voiced frames found"], body)

    if s.get("timing"):
        out += ["## 11. Time taken", "", "One process, one thread, on the machine named above.", ""]
        out += _table(["vocal", "length (s)", "extract_pitch (s)", "analyse (s)", "apply, one maqam (s)", "retune with a pitch track passed in (s)",
                       "memory an Analysis holds (MB)"],
                      [[r["vocal"], _num(r["seconds"], 1), _num(r["extract_pitch_s"], 2), _num(r["analyse_s"], 2), _num(r["apply_s"], 2),
                        _num(r["retune_with_track_s"], 2), _num(r.get("analysis_mb"), 0)] for r in s["timing"]])

    lengths = [t["length_exact"] for key in s for r in s[key] if isinstance(r, dict) and "targets" in r for t in r["targets"]]
    if lengths:
        out += ["## 12. Length", "", f"Output length equal to input length, sample for sample: {sum(lengths)} of {len(lengths)} retuned vocals.", ""]
    return "\n".join(out)


# ------------------------------------------------------------------------------------------ main

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--quick", action="store_true", help="a small subset, safe beside another job")
    parser.add_argument("--jobs", type=int, default=1, help="processes to use (at most 4; each is one thread)")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args(argv)
    jobs = max(1, min(4, args.jobs))
    items = plan(args.quick)
    started = time.time()
    print(f"{len(items)} jobs on {jobs} process(es)", flush=True)
    sections: dict[str, list] = {}
    if jobs == 1:
        done = map(_run, items)
        pool = None
    else:
        pool = multiprocessing.get_context("spawn").Pool(jobs)
        done = pool.imap(_run, items)                    # imap keeps the order, so the tables are stable
    for k, (section, row) in enumerate(done, 1):
        sections.setdefault(section, []).append(row)
        print(f"  {k}/{len(items)} {section}: {row.get('case') or row.get('vocal') or row.get('voice')} ({row['job_s']} s)", flush=True)
    if pool is not None:
        pool.close()
        pool.join()

    import pyworld
    import scipy

    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        commit = "unknown"
    meta = {"schema": SCHEMA, "quick": args.quick, "jobs": jobs, "elapsed_s": round(time.time() - started, 1),
            "finished": time.strftime("%Y-%m-%d %H:%M %Z"), "commit": commit, "python": platform.python_version(), "numpy": np.__version__,
            "scipy": scipy.__version__, "pyworld": getattr(pyworld, "__version__", "unknown"),
            "platform": f"{platform.system()} {platform.release()} {platform.machine()}, {os.cpu_count()} cores",
            "rate": RATE, "tempo": TEMPO}
    data = {"meta": meta, "sections": sections}
    args.out.mkdir(parents=True, exist_ok=True)
    stem = "quick" if args.quick else "evaluation"
    (args.out / f"{stem}.json").write_text(json.dumps(data, indent=1, default=float) + "\n")
    (args.out / f"{stem}.md").write_text(write_markdown(data) + "\n")
    print(f"wrote {args.out / (stem + '.md')} and .json in {meta['elapsed_s']:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
