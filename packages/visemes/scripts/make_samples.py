"""Make the development performances the Stage page plays until the Studio supplies real ones.

Every clip is sung by the formant synthesiser in this package (visemes/synth.py): invented
syllables on invented melodies, no recording and no library song. Each performance is labelled
``origin: "mock"``, ``provider: "mock"`` and ``source.kind: "sample"``.

    packages/visemes/.venv/bin/python packages/visemes/scripts/make_samples.py

Writes ``apps/web/public/stage/samples`` (index.json and one folder per performance) and the exact
truth of each clip to ``packages/visemes/samples/truth`` for the timing measurement. Needs
``ffmpeg`` on the PATH for MP3; without it the clips are written as WAV.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import wave

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "packages" / "contracts"))

from anyspeed_contracts import MAX_PREVIEW_SECONDS, VOCAL_SAMPLE_RATE, Performance, Source  # noqa: E402

from visemes import analyse  # noqa: E402
from visemes.synth import Voice, synthesise  # noqa: E402

CREATED_AT = "2026-12-19T21:00:00Z"          # fixed, so that a rebuild gives the same files
LICENSE = "CC0-1.0"
LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
ARTIST = "AnySpeed formant synthesiser"

# Nominal degrees in cents above the tonic, as tabled in docs/PERSONA_ROADMAP.md (Phase 5).
SCALES = {
    "hijaz": (0, 100, 400, 500, 700, 800, 1000),
    "rast": (0, 200, 350, 500, 700, 900, 1050),
    "bayati": (0, 150, 300, 500, 700, 800, 1000),
    "nahawand": (0, 200, 300, 500, 700, 800, 1100),
    "major": (0, 200, 400, 500, 700, 900, 1100),
    "minor-pentatonic": (0, 300, 500, 700, 1000),
}

# Mock voices: a pitch range, a tract length and a brightness each. They imitate nobody.
VOICES = {
    "rashed": Voice(tonic_hz=110.0, tract=1.0, tilt=1.25, vibrato_hz=5.2, vibrato_cents=30.0, seed=11),
    "layan": Voice(tonic_hz=196.0, tract=1.16, tilt=1.35, vibrato_hz=5.8, vibrato_cents=34.0, breath_db=-38.0, seed=12),
    "zayn": Voice(tonic_hz=146.83, tract=1.04, tilt=1.1, vibrato_hz=5.5, vibrato_cents=12.0, seed=13),
    "nova": Voice(tonic_hz=185.0, tract=1.14, tilt=1.2, vibrato_hz=5.0, vibrato_cents=32.0, seed=14),
}

# (id, persona, maqam id or None, scale, beats per minute, title, score)
PERFORMANCES = [
    ("rashed-hijaz-vocalise", "rashed", "hijaz", "hijaz", 84, "Vocalise on the Hijaz degrees", [
        ("ya", 4, 2), ("_", 5, 0.5), ("_", 4, 0.5), ("_", 3, 1), ("le", 2, 1.5), ("_", 1, 0.5), ("li", 0, 2), ("-", None, 1),
        ("ya", 2, 1), ("_", 3, 0.5), ("_", 4, 0.5), ("le", 5, 1), ("_", 4, 1), ("li", 3, 0.5), ("_", 2, 0.5), ("_", 1, 1), ("a", 0, 3)]),
    ("rashed-rast-hum", "rashed", "rast", "rast", 80, "Hum and vowels on the Rast degrees", [
        ("m", 0, 2, 0.8), ("no", 2, 1), ("_", 3, 1), ("na", 4, 2), ("-", None, 0.5), ("do", 4, 1), ("_", 5, 0.5), ("_", 4, 0.5),
        ("ma", 2, 1), ("_", 1, 1), ("no", 0, 3)]),
    ("layan-bayati-vocalise", "layan", "bayati", "bayati", 88, "Vocalise on the Bayati degrees", [
        ("a", 0, 2, 0.7), ("_", 1, 1, 0.8), ("_", 2, 1), ("ya", 3, 2), ("_", 2, 0.5), ("_", 1, 0.5), ("le", 2, 2), ("-", None, 1),
        ("li", 4, 1.5), ("_", 3, 0.5), ("_", 2, 1), ("_", 1, 1, 0.8), ("a", 0, 3, 0.7)]),
    ("layan-nahawand-lullaby", "layan", "nahawand", "nahawand", 100, "Lullaby syllables on the Nahawand degrees", [
        ("la", 0, 1), ("la", 2, 1), ("lu", 4, 2), ("la", 3, 1), ("la", 2, 1), ("lu", 1, 2), ("-", None, 1),
        ("na", 2, 1), ("na", 4, 1), ("ni", 5, 1.5), ("_", 4, 0.5), ("na", 2, 1), ("mu", 1, 1, 0.8), ("la", 0, 3, 0.8)]),
    ("zayn-pop-hook", "zayn", None, "major", 120, "Pop hook in nonsense syllables", [
        ("na", 0, 0.5), ("na", 0, 0.5), ("na", 2, 1), ("he", 4, 1), ("-", None, 0.5), ("yo", 4, 0.5), ("na", 2, 0.5), ("na", 2, 0.5),
        ("na", 4, 1), ("he", 5, 1), ("-", None, 0.5), ("yo", 4, 0.5), ("o", 2, 1), ("_", 1, 0.5), ("_", 0, 0.5), ("we", 2, 1), ("go", 0, 2),
        ("-", None, 1), ("pa", 4, 0.5), ("pa", 4, 0.5), ("da", 5, 1), ("pa", 4, 0.5), ("pa", 2, 0.5), ("da", 0, 2)]),
    ("zayn-pop-syllables", "zayn", None, "major", 112, "Pop line with sibilants and stops", [
        ("Sa", 0, 1), ("la", 2, 1), ("la", 4, 1), ("-", None, 0.5), ("so", 4, 0.5), ("fi", 5, 1), ("ya", 4, 1), ("-", None, 1),
        ("ti", 2, 0.5), ("ki", 2, 0.5), ("ta", 4, 1), ("so", 2, 1), ("Su", 0, 2)]),
    ("nova-rnb-run", "nova", None, "minor-pentatonic", 84, "R&B run on one vowel at a time", [
        ("u", 4, 1.5), ("_", 3, 0.25), ("_", 2, 0.25), ("_", 1, 0.5), ("_", 2, 0.5), ("ye", 3, 1), ("_", 2, 0.5), ("_", 1, 0.5), ("a", 0, 2),
        ("-", None, 1), ("m", 2, 1, 0.8), ("o", 4, 1), ("_", 5, 0.5), ("_", 4, 0.25), ("_", 3, 0.25), ("_", 2, 0.5), ("_", 1, 0.5), ("u", 0, 2.5)]),
    ("nova-rnb-swell", "nova", None, "minor-pentatonic", 80, "R&B phrase that swells and fades", [
        ("mu", 0, 1, 0.4), ("_", 1, 1, 0.5), ("lo", 2, 2, 0.7), ("-", None, 0.5), ("se", 3, 1, 0.8), ("ya", 4, 2, 1.0), ("_", 3, 0.5),
        ("_", 2, 0.5), ("fo", 1, 1, 0.7), ("ha", 0, 3, 0.5)]),
]


def write_wav(path: pathlib.Path, audio: np.ndarray, rate: int) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(audio, -1, 1) * 32767.0).round().astype("<i2").tobytes())


def encode_mp3(ffmpeg: str, wav: pathlib.Path, mp3: pathlib.Path) -> np.ndarray:
    """Encode, then decode again: the tracks are computed from what a player will actually hear."""
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-threads", "1", "-i", str(wav), "-ac", "1", "-ar", str(VOCAL_SAMPLE_RATE),
                    "-codec:a", "libmp3lame", "-b:a", "64k", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact", str(mp3)], check=True)
    raw = subprocess.run([ffmpeg, "-loglevel", "error", "-threads", "1", "-i", str(mp3), "-f", "f32le", "-ac", "1", "-ar", str(VOCAL_SAMPLE_RATE), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype="<f4").copy()


def lag_ms(reference: np.ndarray, other: np.ndarray, rate: int) -> float:
    """How much later ``other`` is than ``reference`` (cross-correlation of the envelopes' fine structure)."""
    n = min(len(reference), len(other))
    size = 1 << (2 * n - 1).bit_length()
    corr = np.fft.irfft(np.fft.rfft(other[:n], size) * np.conj(np.fft.rfft(reference[:n], size)), size)
    k = int(np.argmax(corr))
    return (k if k < size // 2 else k - size) * 1000.0 / rate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=pathlib.Path, default=ROOT / "apps" / "web" / "public" / "stage" / "samples")
    parser.add_argument("--truth", type=pathlib.Path, default=HERE.parent / "samples" / "truth")
    args = parser.parse_args()
    ffmpeg = shutil.which("ffmpeg")
    for folder in (args.out, args.truth):
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)

    index, report = [], []
    for pid, persona, maqam, scale, bpm, title, score in PERFORMANCES:
        audio, truth = synthesise(score, VOICES[persona], scale_cents=SCALES[scale], bpm=bpm, sample_rate=VOCAL_SAMPLE_RATE)
        assert truth.duration_s <= MAX_PREVIEW_SECONDS, (pid, truth.duration_s)
        folder = args.out / pid
        folder.mkdir()
        wav = folder / "audio.wav"
        write_wav(wav, audio, VOCAL_SAMPLE_RATE)
        if ffmpeg:
            heard = encode_mp3(ffmpeg, wav, folder / "audio.mp3")
            wav.unlink()
            audio_name, mime = "audio.mp3", "audio/mpeg"
        else:
            heard, audio_name, mime = audio, "audio.wav", "audio/wav"
        duration = round(len(heard) / VOCAL_SAMPLE_RATE, 3)
        visemes, expression = analyse(heard, VOCAL_SAMPLE_RATE)
        performance = Performance(
            id=pid, persona_id=persona, maqam_id=maqam,
            source=Source(kind="sample", title=f"{title} (synthesised)", artist=ARTIST, license=LICENSE, license_url=LICENSE_URL,
                          start_s=0.0, duration_s=duration),
            audio_url=audio_name, audio_mime=mime, duration_s=duration, visemes_url="visemes.json", expression_url="expression.json",
            pitch_url=None, origin="mock", provider="mock", credits_estimated=0, credits_charged=0, attribution=None, created_at=CREATED_AT)
        (folder / "performance.json").write_text(json.dumps(performance.to_dict(), indent=2) + "\n")
        (folder / "visemes.json").write_text(json.dumps(visemes.to_dict(), separators=(",", ":")) + "\n")
        (folder / "expression.json").write_text(json.dumps(expression.to_dict(), separators=(",", ":")) + "\n")
        (args.truth / f"{pid}.json").write_text(json.dumps({"id": pid, "persona_id": persona, **truth.to_dict()}, indent=1) + "\n")
        index.append(f"{pid}/performance.json")
        report.append({"id": pid, "duration_s": duration, "cues": len(visemes.cues), "visemes": sorted({c.v for c in visemes.cues}),
                       "audio_bytes": (folder / audio_name).stat().st_size, "codec_lag_ms": round(lag_ms(audio, heard, VOCAL_SAMPLE_RATE), 2)})
    (args.out / "index.json").write_text(json.dumps({"schema": "anyspeed.performance-index/1", "performances": index}, indent=2) + "\n")
    (args.truth.parent / "report.json").write_text(json.dumps({"ffmpeg": bool(ffmpeg), "performances": report}, indent=1) + "\n")
    for row in report:
        print(row)


if __name__ == "__main__":
    main()
