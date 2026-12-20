from __future__ import annotations

import json

import numpy as np
import pytest

import maqam
from maqam import cli, report, specs

sf = pytest.importorskip("soundfile")


def _peak_hz(x, rate, lo, hi):
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    freqs = np.fft.rfftfreq(len(x), 1 / rate)
    band = (freqs >= lo) & (freqs <= hi)
    return float(freqs[band][np.argmax(spectrum[band])])


def test_drone_sits_low_on_the_tonic_with_the_maqams_fifth():
    bayati = specs.get_maqam("bayati", "egyptian")                 # fifth at 707 cents
    d = maqam.drone(293.66, 4.0, 16000, maqam=bayati, level=0.2)
    assert d.dtype == np.float32 and len(d) == 64000 and abs(float(np.max(np.abs(d))) - 0.2) < 1e-3
    assert abs(_peak_hz(d, 16000, 60, 100) - 73.4) < 0.5            # D2: the tonic, two octaves down
    fifth = 73.415 * 2 ** (707 / 1200)
    assert abs(_peak_hz(d, 16000, 105, 115) - fifth) < 0.5
    alone = maqam.drone(293.66, 4.0, 16000, fifth=False)
    assert np.abs(np.fft.rfft(alone))[int(fifth * 4)] < 0.05 * np.abs(np.fft.rfft(d))[int(fifth * 4)]


def test_command_line_demo_retune_report(tmp_path, capsys):
    demo, out, drone, notes_json = (str(tmp_path / n) for n in ("demo.wav", "out.wav", "drone.wav", "notes.json"))
    assert cli.main(["demo", "--out", demo, "--sample-rate", "16000", "--tempo", "200", "--melody", "sway", "--tonic-hz", "196"]) == 0
    assert cli.main(["retune", demo, "--maqam", "rast", "--out", out, "--drone", drone, "--report", notes_json, "--flavour", "egyptian"]) == 0
    printed = capsys.readouterr().out
    assert "Rast (egyptian)" in printed and "within 15 cents" in printed
    a, rate = sf.read(demo)
    b, rate_b = sf.read(out)
    assert rate == rate_b == 16000 and len(a) == len(b) == len(sf.read(drone)[0])
    saved = json.loads(open(notes_json, encoding="utf-8").read())
    assert saved["maqam"]["id"] == "rast" and saved["within_15_cents"] >= 0.8 and len(saved["notes_after"]) == len(saved["notes_before"])

    # the report on the result, against the maqam it was retuned to
    assert cli.main(["report", out, "--maqam", "rast", "--flavour", "egyptian", "--tonic-hz", str(saved["tonic_hz"])]) == 0
    text = capsys.readouterr().out
    assert "measured against: Rast (egyptian)" in text and "% within 15 cents" in text
    assert cli.main(["report", out, "--maqam", "rast", "--flavour", "egyptian", "--tonic-hz", str(saved["tonic_hz"]), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["schema"] == report.SCHEMA and rep["within"] >= 0.8

    assert cli.main(["list", "--flavour", "syrian"]) == 0
    assert "356" in capsys.readouterr().out
    assert cli.main(["retune", str(tmp_path / "missing.wav"), "--maqam", "rast", "--out", out]) == 2
