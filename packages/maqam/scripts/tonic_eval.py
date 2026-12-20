#!/usr/bin/env python
"""How well the tonic is found, and how often the engine says it is unsure: on vocals made here
(the truth is known) and on real library songs (the truth is not).

    python scripts/tonic_eval.py                     # all three sets; pitch curves cached in out/tonic-cache
    python scripts/tonic_eval.py --sets realistic    # one set
    python scripts/tonic_eval.py --label before      # name the run in the output file

Writes ``results/tonic-<label>.json`` and ``.md``. The three sets:

``clean``      the tonic test set of ``evaluate.py``: six melodies, four voices, two keys, plus five
               maqamat (68 vocals, synthesised, in tune).
``realistic``  the same melodies made harder in the ways real vocals are: sung 25 cents out of tune,
               with the accompaniment leaking in at -20 dB (a separated vocal) and with it at the
               vocal's own level (a song that was not separated). The accompaniment is a block-chord
               progression in the melody's key, synthesised here. The truth is still known.
``library``    the Studio's library previews whose licence allows changes and that the Studio's table
               says are sung (``services/studio/studio/singing.json``, at least half the window sung):
               the 15 s with the most singing and, where the preview allows, a second 15 s window.
               There is no true tonic. What is reported: how often the engine says it is unsure, how
               often the two windows of one song agree, and how often the tonic agrees with a key read
               from the whole mix's spectrum by a different method (a Krumhansl-Kessler profile on a
               chromagram). That key is itself unreliable on these songs (it agrees with itself across
               the two windows only about half the time), so agreement is reported only on the songs
               where it is stable, and it is a weak reference, not the truth.

The library audio is the whole mix: Demucs is not installed on the machine this was written on,
and without it the Studio hands the whole mix to the engine. The numbers say what the engine does
with that input, which is what the Studio does today.
"""
from __future__ import annotations

import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

import argparse
import dataclasses
import json
import math
import multiprocessing
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "contracts"))
sys.path.insert(0, str(HERE / "scripts"))

import numpy as np  # noqa: E402

from anyspeed_contracts import MAQAM_IDS, PitchTrack  # noqa: E402
from maqam import pitch as pitch_mod, resynth, specs, synth, tonic  # noqa: E402

RATE = 16000
LIB_RATE = 44100
WINDOW_S = 15.0
RIGHT_CENTS = 25.0           # a tonic within this of the true one's pitch class is right (as in MAQAM_ENGINE.md 4.6)
AGREE_CENTS = 50.0           # library: the same semitone as the reference key
KK_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KK_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
VOICE_TONICS = {"bass": (98.0, 110.0), "tenor": (130.81, 155.0), "alto": (196.0, 226.0), "soprano": (261.63, 300.0)}


def _class_distance(a_cents: float, b_cents: float) -> float:
    return abs((a_cents - b_cents + 600.0) % 1200.0 - 600.0)


def _f0(audio: np.ndarray, rate: int) -> np.ndarray:
    """The pitch curve the engine itself works from (WORLD Harvest + StoneMask, 5 ms)."""
    x = pitch_mod.to_mono_float(audio)
    work = max(rate, resynth.MIN_RATE)
    return resynth.analyse(resynth.resample(x, rate, work), work).f0.astype(np.float32)


# ------------------------------------------------------------------------------- synthetic sets

def _accompaniment(truth: synth.Truth, rate: int, n: int, seed: int) -> np.ndarray:
    """Block chords in the melody's key, an octave and a fifth below the tonic: I IV V I (major) or
    i iv V i (minor), two seconds each, every chord tone a few decaying harmonics."""
    rng = np.random.default_rng(seed)
    minor = truth.mode in ("minor", "nahawand")
    third = 300.0 if minor else 400.0
    chords = [(0.0, third, 700.0), (500.0, 500.0 + third, 1200.0), (700.0, 1100.0, 1400.0), (0.0, third, 700.0)]
    t = np.arange(n) / rate
    root = truth.tonic_hz / 2.0
    y = np.zeros(n)
    chord_s = 2.0
    for k in range(int(math.ceil(n / rate / chord_s))):
        a, b = int(k * chord_s * rate), min(n, int((k + 1) * chord_s * rate))
        if a >= n:
            break
        env = np.exp(-np.arange(b - a) / rate / 1.5)
        for c in chords[k % len(chords)]:
            f = root * 2.0 ** (c / 1200.0)
            for h in range(1, 6):
                if f * h < rate / 2:
                    y[a:b] += env * np.sin(2 * math.pi * f * h * t[a:b] + rng.uniform(0, 2 * math.pi)) / h ** 1.3
    return y


def _rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x)))) + 1e-12


def synth_job(case: dict) -> dict:
    voice = synth.VOICES[case["voice"]]
    if case.get("detune"):
        voice = dataclasses.replace(voice, intonation_cents=float(case["detune"]))
    scale = specs.get_maqam(case["source_maqam"]).degrees_cents if case.get("source_maqam") else None
    audio, truth = synth.render_melody(case["melody"], case["tonic_hz"], RATE, voice=voice, scale=scale, mode=case.get("source_maqam"),
                                       tempo_bpm=case.get("tempo", 80.0), seed=case["seed"])
    if case.get("backing_db") is not None:
        backing = _accompaniment(truth, RATE, len(audio), case["seed"])
        backing *= _rms(audio) / _rms(backing) * 10.0 ** (case["backing_db"] / 20.0)
        audio = audio + backing
        audio = audio / max(1.0, float(np.max(np.abs(audio))) / 0.95)
    return {**{k: v for k, v in case.items() if k != "seed"}, "true_hz": truth.tonic_hz, "mode": truth.mode, "f0": _f0(audio, RATE)}


def clean_cases() -> list[dict]:
    out, seed = [], 100
    for melody in synth.MELODIES:
        for voice, tonics in VOICE_TONICS.items():
            for tonic_hz in tonics:
                seed += 1
                out.append({"set": "clean", "melody": melody, "voice": voice, "tonic_hz": tonic_hz, "seed": seed})
    for source in MAQAM_IDS:
        for melody, voice, tonic_hz in (("arch", "tenor", 146.83), ("lament", "alto", 204.0), ("sway", "bass", 98.0), ("call", "soprano", 270.0)):
            seed += 1
            out.append({"set": "clean", "melody": melody, "voice": voice, "tonic_hz": tonic_hz, "seed": seed, "source_maqam": source})
    return out


def realistic_cases() -> list[dict]:
    out, seed = [], 500
    conditions = (("out of tune 25 c", {"detune": 25.0}), ("leak -20 dB", {"backing_db": -20.0}),
                  ("not separated (0 dB)", {"backing_db": 0.0}), ("out of tune + leak", {"detune": 25.0, "backing_db": -20.0}))
    for name, extra in conditions:
        for melody in ("arch", "lament", "call", "sway", "melisma", "open"):
            for voice, tonics in VOICE_TONICS.items():
                seed += 1
                out.append({"set": "realistic", "condition": name, "melody": melody, "voice": voice, "tonic_hz": tonics[seed % 2],
                            "seed": seed, **extra})
    return out


# ------------------------------------------------------------------------------- library set

def _decode(path: str) -> np.ndarray:
    """Mono float32 at LIB_RATE. libsndfile reads MP3 itself (1.1 and later); ffmpeg is the fallback."""
    try:
        import soundfile as sf

        x, rate = sf.read(path, dtype="float32", always_2d=True)
        return resynth.resample(x.mean(axis=1), int(rate), LIB_RATE).astype(np.float32)
    except Exception:                                          # noqa: BLE001 - try ffmpeg instead
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise
    raw = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(LIB_RATE), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def harmony_key(x: np.ndarray, rate: int) -> dict:
    """Key of a mix from its long-term spectrum: tuning from the spectral peaks, a 12-bin chromagram,
    the best of the 24 Krumhansl-Kessler profiles. Independent of the engine's pitch tracking."""
    n, hop = 8192, 4096
    win = np.hanning(n)
    starts = range(0, max(1, len(x) - n), hop)
    spec = np.mean([np.abs(np.fft.rfft(x[i:i + n] * win)) for i in starts], axis=0)
    f = np.fft.rfftfreq(n, 1.0 / rate)
    sel = (f > 80.0) & (f < 2000.0)
    c = 1200.0 * np.log2(f[sel] / 55.0)
    w = np.sqrt(spec[sel])
    peaks = w * (w > np.percentile(w, 90))
    tune = (np.angle(np.sum(peaks * np.exp(2j * np.pi * (c % 100.0) / 100.0))) * 100.0 / (2 * np.pi)) % 100.0
    tune = tune - 100.0 if tune > 50.0 else tune
    chroma = np.bincount(np.round((c - tune) / 100.0).astype(int) % 12, weights=w, minlength=12)
    best = max(((float(np.corrcoef(chroma, np.roll(p, k))[0, 1]), m, k) for m, p in (("major", KK_MAJOR), ("minor", KK_MINOR)) for k in range(12)))
    return {"tonic_cents": (best[2] * 100.0 + tune) % 1200.0, "mode": best[1], "r": best[0]}


def library_items() -> list[tuple[str, str, float, float]]:
    rows = json.loads((REPO / "services" / "api" / "data" / "tracks.json").read_text(encoding="utf-8"))
    singing = json.loads((REPO / "services" / "studio" / "studio" / "singing.json").read_text(encoding="utf-8"))["tracks"]
    sys.path.insert(0, str(REPO / "services" / "studio"))
    from studio import licenses                                       # the Studio's own licence check

    items = []
    audio_dir = REPO / "data" / "library" / "previews"
    for row in rows:
        tid = str(row["id"])
        sung = singing.get(tid)
        licence = row.get("license") or {}
        path = audio_dir / Path(str(row.get("audio_file") or f"{tid}.mp3")).name
        if not sung or sung["sung"] < 0.5 or not path.is_file():
            continue
        if licenses.classify(licence.get("name"), licence.get("url"))[0] != licenses.ALLOWS:
            continue
        items.append((tid, str(path), float(sung["start_s"]), float(sung["sung"])))
    return items


def library_job(item: tuple[str, str, float, float]) -> list[dict]:
    tid, path, start, _ = item
    x = _decode(path)
    dur = len(x) / LIB_RATE
    starts = [start] + [s for s in (0.0, 15.0) if abs(s - start) >= WINDOW_S / 2 and s + WINDOW_S <= dur + 0.5][:1]
    out = []
    for k, s in enumerate(starts):
        a = int(round(s * LIB_RATE))
        seg = x[a:a + int(WINDOW_S * LIB_RATE)]
        out.append({"set": "library", "id": tid, "window": k, "start_s": s, "key": harmony_key(seg, LIB_RATE), "f0": _f0(seg, LIB_RATE)})
    return out


# ------------------------------------------------------------------------------- scoring

def _estimate(f0: np.ndarray) -> tonic.TonicEstimate | None:
    try:
        return tonic.analyse(PitchTrack(hop_s=resynth.FRAME_S, f0_hz=tuple(float(v) for v in f0)))
    except ValueError:
        return None


def _cents(hz: float) -> float:
    return 1200.0 * math.log2(hz / 55.0)


def score_synthetic(rows: list[dict]) -> list[dict]:
    groups: dict[str, dict] = {}
    for r in rows:
        e = _estimate(r["f0"])
        key = r.get("condition", "clean") if r["set"] == "realistic" else ("clean, sung in a maqam" if r.get("source_maqam") else "clean, major and minor")
        g = groups.setdefault(key, {"group": key, "vocals": 0, "right": 0, "unsure": 0, "unsure_when_right": 0, "unsure_when_wrong": 0,
                                    "sure_and_wrong": 0, "errors": []})
        g["vocals"] += 1
        right = e is not None and _class_distance(_cents(e.tonic_hz), _cents(r["true_hz"])) < RIGHT_CENTS
        unsure = e is None or not e.confident
        g["right"] += right
        g["unsure"] += unsure
        g["unsure_when_right"] += unsure and right
        g["unsure_when_wrong"] += unsure and not right
        g["sure_and_wrong"] += (not unsure) and not right
        if e is not None and not right:
            g["errors"].append(round((_cents(e.tonic_hz) - _cents(r["true_hz"])) % 1200.0))
    return list(groups.values())


def score_library(rows: list[dict]) -> dict:
    est = {(r["id"], r["window"]): (_estimate(r["f0"]), r) for r in rows}
    est = {k: v for k, v in est.items() if v[0] is not None}
    unsure = sum(not e.confident for e, _ in est.values())
    maqam_named = sum(e.mode in MAQAM_IDS for e, _ in est.values())
    pairs = [(est[(i, 0)], est[(i, 1)]) for (i, w) in est if w == 0 and (i, 1) in est]
    same = sum(_class_distance(_cents(a[0].tonic_hz), _cents(b[0].tonic_hz)) < AGREE_CENTS for a, b in pairs)
    both_sure = [(a, b) for a, b in pairs if a[0].confident and b[0].confident]
    same_sure = sum(_class_distance(_cents(a[0].tonic_hz), _cents(b[0].tonic_hz)) < AGREE_CENTS for a, b in both_sure)
    key_same = sum(_class_distance(a[1]["key"]["tonic_cents"], b[1]["key"]["tonic_cents"]) < AGREE_CENTS for a, b in pairs)
    stable = {a[1]["id"] for a, b in pairs if _class_distance(a[1]["key"]["tonic_cents"], b[1]["key"]["tonic_cents"]) < AGREE_CENTS}
    ref = [(e, r) for (i, _), (e, r) in est.items() if i in stable]
    agree = [(_class_distance(_cents(e.tonic_hz), r["key"]["tonic_cents"]) < AGREE_CENTS, e.confident) for e, r in ref]
    scores = sorted(e.score for e, _ in est.values())
    return {
        "songs": len({i for i, _ in est}), "windows": len(est), "unsure": unsure, "named_a_maqam": maqam_named,
        "score_p10_p50_p90": [round(float(np.percentile(scores, q)), 3) for q in (10, 50, 90)],
        "window_pairs": len(pairs), "pairs_same_tonic": same, "pairs_both_sure": len(both_sure), "pairs_both_sure_same_tonic": same_sure,
        "reference_key_stable_songs": len(stable), "reference_key_pairs_same": key_same,
        "reference_windows": len(agree), "agree_with_reference": sum(a for a, _ in agree),
        "sure_windows": sum(c for _, c in agree), "sure_and_agree": sum(a and c for a, c in agree),
        "unsure_and_agree": sum(a and not c for a, c in agree),
    }


def _markdown(label: str, synthetic: list[dict], library: dict | None) -> str:
    lines = [f"# Tonic detection: {label}", "", "Made by `packages/maqam/scripts/tonic_eval.py`. Right: within 25 cents of the true tonic's pitch class.", ""]
    if synthetic:
        lines += ["| Vocals | n | Tonic right | Reported unsure | Unsure, tonic right | Unsure, tonic wrong | Sure but wrong |",
                  "|---|---|---|---|---|---|---|"]
        for g in synthetic:
            lines.append(f"| {g['group']} | {g['vocals']} | {g['right']} | {g['unsure']} | {g['unsure_when_right']} | {g['unsure_when_wrong']} | {g['sure_and_wrong']} |")
        lines.append("")
    if library:
        L = library
        lines += [f"**Library** (whole mix, no separation): {L['songs']} songs, {L['windows']} windows of 15 s.", "",
                  f"- reported unsure: {L['unsure']} of {L['windows']} windows; source scale named as a maqam: {L['named_a_maqam']}",
                  f"- fit score (10th, 50th, 90th percentile): {L['score_p10_p50_p90']}",
                  f"- two windows of one song give the same tonic: {L['pairs_same_tonic']} of {L['window_pairs']} songs; "
                  f"when both are reported sure: {L['pairs_both_sure_same_tonic']} of {L['pairs_both_sure']}",
                  f"- the reference key (chromagram of the mix) is the same in both windows for {L['reference_key_pairs_same']} of {L['window_pairs']} songs; "
                  f"on those {L['reference_windows']} windows the tonic agrees with it in {L['agree_with_reference']} "
                  f"({L['sure_and_agree']} of {L['sure_windows']} reported sure, {L['unsure_and_agree']} of {L['reference_windows'] - L['sure_windows']} reported unsure)", ""]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sets", nargs="+", default=["clean", "realistic", "library"], choices=["clean", "realistic", "library"])
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--label", default="current")
    ap.add_argument("--cache", type=Path, default=HERE / "out" / "tonic-cache", help="pitch curves are kept here (git-ignored)")
    args = ap.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    rows: dict[str, list[dict]] = {}
    for name in args.sets:
        cached = args.cache / f"{name}.npy"
        if cached.exists():
            rows[name] = list(np.load(cached, allow_pickle=True))
            continue
        t0 = time.time()
        with multiprocessing.Pool(args.jobs) as pool:
            if name == "library":
                rows[name] = [r for part in pool.map(library_job, library_items()) for r in part]
            else:
                rows[name] = pool.map(synth_job, clean_cases() if name == "clean" else realistic_cases())
        np.save(cached, np.array(rows[name], dtype=object), allow_pickle=True)
        print(f"{name}: {len(rows[name])} pitch curves in {time.time() - t0:.0f} s", file=sys.stderr)
    synthetic = score_synthetic(rows.get("clean", []) + rows.get("realistic", []))
    library = score_library(rows["library"]) if "library" in rows else None
    out = HERE / "results"
    for g in synthetic:
        g["errors"] = sorted(g["errors"])
    (out / f"tonic-{args.label}.json").write_text(json.dumps({"schema": "anyspeed.maqam.tonic-eval/1", "label": args.label,
                                                               "synthetic": synthetic, "library": library}, indent=1, default=lambda o: o.item()) + "\n", encoding="utf-8")
    md = _markdown(args.label, synthetic, library)
    (out / f"tonic-{args.label}.md").write_text(md + "\n", encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
