"""The pipeline and its replaceable stages."""
from __future__ import annotations

import json
import sys
import types

import numpy as np
import pytest

from anyspeed_contracts import (ELEVENLABS_ATTRIBUTION, MAQAM_IDS, ExpressionTrack, MaqamResult, MaqamSpec, Performance, PitchTrack,
                                VisemeCue, VisemeTrack)

from studio import audio
from studio.app import build_studio
from studio.mix import mix
from studio.pipeline import STAGE_NAMES, PerformanceRequest, run_performance
from studio.separate import STEMS, DemucsSeparator, PassThroughSeparator, Separator, build_separator
from studio.stages import load_maqam, load_visemes
from studio.standins import maqam_standin, visemes_standin

from .conftest import as_real, live

ID = "0123456789abcdef0123456789abcdef"


def perform(studio, personas, performance_id=ID, **kwargs):
    request = PerformanceRequest(persona=personas.get(kwargs.pop("persona", "rashed")).persona, source=kwargs.pop("source", {"kind": "sample"}),
                                 duration_s=kwargs.pop("duration_s", 3.0), **kwargs)
    seen: list[str] = []
    performance = run_performance(studio, request, performance_id, seen.append)
    return performance, seen


def test_the_stages_run_in_the_contracts_order_and_write_every_file(settings):
    studio, personas, _ = build_studio(settings)
    performance, seen = perform(studio, personas, provider="mock")
    assert tuple(seen) == STAGE_NAMES == ("separate", "voice", "pitch", "maqam", "mix", "visemes")
    folder = settings.performances_dir / ID
    assert sorted(p.name for p in folder.iterdir()) == ["audio.wav", "expression.json", "performance.json", "pitch.json", "visemes.json"]
    manifest = Performance.from_dict(json.loads((folder / "performance.json").read_text()))
    assert manifest == performance
    assert (manifest.origin, manifest.provider, manifest.attribution, manifest.maqam_id) == ("mock", "mock", None, None)
    assert (manifest.audio_url, manifest.audio_mime, manifest.visemes_url) == ("audio.wav", "audio/wav", "visemes.json")
    assert manifest.source.kind == "sample" and manifest.source.license and manifest.source.duration_s == 3.0
    mixed = audio.load_vocal(folder / "audio.wav")
    assert len(mixed) == 3 * audio.SR and manifest.duration_s == 3.0
    visemes = VisemeTrack.from_dict(json.loads((folder / "visemes.json").read_text()))
    expression = ExpressionTrack.from_dict(json.loads((folder / "expression.json").read_text()))
    pitch = PitchTrack.from_dict(json.loads((folder / "pitch.json").read_text()))
    assert visemes.duration_s == 3.0 and visemes.cues[0].t == 0
    assert abs(pitch.duration_s - 3.0) < 0.02 and abs(len(expression.energy) * expression.hop_s - 3.0) < 0.03
    assert not list(settings.work_dir.iterdir())                         # nothing is left lying in the work folder


def test_the_default_request_spends_nothing_and_is_labelled_local(settings):
    studio, personas, ledger = build_studio(settings)
    performance, _ = perform(studio, personas)                            # provider "auto", allow_live False
    assert (performance.origin, performance.provider, performance.credits_charged, performance.attribution) == ("local", "local-dsp", 0, None)
    assert ledger.calls() == []


def test_a_live_performance_carries_the_attribution_and_its_true_cost(settings, fake):
    studio, personas, ledger = build_studio(live(settings, fake), as_real)
    before = fake.character_count
    performance, _ = perform(studio, personas, allow_live=True)
    assert (performance.origin, performance.provider) == ("live", "elevenlabs")
    assert performance.attribution == ELEVENLABS_ATTRIBUTION == "Voice conversion: elevenlabs.io"
    assert performance.credits_estimated == 60 and performance.credits_charged == fake.character_count - before == 69
    again, _ = perform(studio, personas, performance_id="f" * 32, allow_live=True)
    assert (again.origin, again.credits_charged, again.attribution) == ("cached", 0, ELEVENLABS_ATTRIBUTION)
    assert fake.conversions == 1
    assert audio.load_vocal(settings.performances_dir / ID / "audio.wav").shape == (3 * audio.SR,)


def test_one_conversion_serves_every_maqam(settings, fake, monkeypatch):
    """Converting before the maqam step: the paid part does not depend on the maqam."""
    monkeypatch.setitem(sys.modules, "maqam", _fake_maqam_package())
    studio, personas, _ = build_studio(live(settings, fake), as_real)
    for index, maqam_id in enumerate(MAQAM_IDS):
        performance, _ = perform(studio, personas, performance_id=f"{index:032x}", maqam_id=maqam_id, allow_live=True)
        assert performance.maqam_id == maqam_id
        assert performance.origin == ("live" if index == 0 else "cached")
    assert fake.conversions == 1


def test_a_converted_vocal_that_comes_back_late_is_moved_back(settings, fake):
    fake.fail = "late"                                                    # the fake adds 40 ms in front
    studio, personas, _ = build_studio(live(settings, fake), as_real)
    perform(studio, personas, allow_live=True)
    mixed = audio.load_vocal(settings.performances_dir / ID / "audio.wav")
    original = audio.excerpt(studio.sources.cut({"kind": "sample"}, duration_s=3.0).samples, 0, 3.0)
    second_note = int(0.95 * audio.SR)

    def first_sound(x):
        return int(np.argmax(np.abs(x[second_note:]) > 0.04))

    # MP3 coding adds its own small delay on top of the 40 ms; after alignment the note starts within 10 ms of the original
    assert abs(first_sound(mixed) - first_sound(original)) <= 0.010 * audio.SR


# ---------------------------------------------------------------- stand-ins and their replacement

def test_the_stand_ins_are_used_when_the_real_packages_are_absent(settings):
    assert "maqam" not in sys.modules and "visemes" not in sys.modules
    assert load_maqam().is_stand_in and load_maqam().impl is maqam_standin
    assert load_visemes().is_stand_in and load_visemes().impl is visemes_standin


def test_with_the_stand_in_no_maqam_is_claimed(settings):
    studio, personas, _ = build_studio(settings)
    performance, _ = perform(studio, personas, provider="mock", maqam_id="rast")
    assert performance.maqam_id is None                                   # nothing was retuned, so nothing says it was
    result = maqam_standin.retune(np.zeros(4410, dtype=np.float32), audio.SR, "rast", tonic_hz=220.0)
    assert isinstance(result, MaqamResult) and result.warnings == [maqam_standin.NOT_RETUNED]
    assert result.tonic_detected is False and result.within_15_cents is None and len(result.audio) == 4410


def test_the_stand_in_lists_the_five_maqamat_of_the_roadmap():
    specs = maqam_standin.list_maqamat()
    assert [s.id for s in specs] == list(MAQAM_IDS)
    table = {s.id: (s.degrees_cents, s.backing) for s in specs}
    assert table["rast"] == ((0, 200, 350, 500, 700, 900, 1050), "reduced")
    assert table["nahawand"] == ((0, 200, 300, 500, 700, 800, 1100), "full")
    assert table["saba"][0] == (0, 150, 300, 400, 700, 800, 1000) and table["bayati"][1] == "reduced"
    assert all(s.flavour == "nominal" for s in specs)


class _Calls:
    retune: list = []
    analyse: int = 0


def _fake_maqam_package() -> types.ModuleType:
    """What packages/maqam looks like from the Studio's side: the contract's signatures and nothing else."""
    module = types.ModuleType("maqam")
    module.__version__ = "9.9.9"
    _Calls.retune = []

    def list_maqamat(flavour: str = "nominal"):
        return [MaqamSpec(m, m.title(), (0.0, 200.0, 350.0, 500.0, 700.0, 900.0, 1050.0), "reduced" if m == "rast" else "full", flavour)
                for m in MAQAM_IDS]

    def retune(vocal, sample_rate, maqam_id, *, tonic_hz=None, flavour="nominal", pitch=None):
        _Calls.retune.append((maqam_id, tonic_hz, pitch is not None))
        return MaqamResult(audio=np.asarray(vocal, dtype=np.float32) * 0.5, sample_rate=sample_rate, maqam_id=maqam_id,
                           tonic_hz=tonic_hz or 196.0, tonic_detected=tonic_hz is None, notes_before=[], notes_after=[], within_15_cents=1.0)

    module.list_maqamat, module.retune, module.extract_pitch = list_maqamat, retune, maqam_standin.extract_pitch
    return module


def test_the_real_maqam_package_replaces_the_stand_in_by_being_importable(settings, monkeypatch):
    monkeypatch.setitem(sys.modules, "maqam", _fake_maqam_package())
    stage = load_maqam()
    assert stage.label == "maqam 9.9.9" and not stage.is_stand_in
    studio, personas, _ = build_studio(settings)                          # no setting was changed
    assert studio.maqam.label == "maqam 9.9.9"
    performance, _ = perform(studio, personas, provider="mock", maqam_id="rast", tonic_hz=196.0)
    assert performance.maqam_id == "rast"
    assert _Calls.retune == [("rast", 196.0, True)]


def test_the_real_viseme_package_replaces_the_stand_in_by_being_importable(settings, monkeypatch):
    module = types.ModuleType("visemes")
    _Calls.analyse = 0

    def analyse(vocal, sample_rate, *, pitch=None):
        _Calls.analyse += 1
        duration = len(vocal) / sample_rate
        return (VisemeTrack(duration, (VisemeCue(0.0, "sil"), VisemeCue(0.5, "O", 0.8))),
                ExpressionTrack(0.5, (0.1,) * int(duration * 2), (None,) * int(duration * 2)))

    module.analyse = analyse
    monkeypatch.setitem(sys.modules, "visemes", module)
    studio, personas, _ = build_studio(settings)
    assert studio.visemes.label == "visemes"
    perform(studio, personas, provider="mock")
    track = json.loads((settings.performances_dir / ID / "visemes.json").read_text())
    assert _Calls.analyse == 1 and [c["v"] for c in track["cues"]] == ["sil", "O"]


def test_a_package_that_lacks_a_function_does_not_replace_the_stand_in(monkeypatch):
    broken = types.ModuleType("maqam")
    broken.list_maqamat = maqam_standin.list_maqamat                      # no retune, no extract_pitch
    monkeypatch.setitem(sys.modules, "maqam", broken)
    assert load_maqam().is_stand_in


def test_the_viseme_stand_in_opens_on_sound_and_closes_on_silence(sample):
    clip = sample[: 3 * audio.SR]                                         # notes at 0-0.88, 1-1.88, 2-2.88 s
    visemes, expression = visemes_standin.analyse(clip, audio.SR, pitch=maqam_standin.extract_pitch(clip, audio.SR))
    assert visemes.duration_s == 3.0 and visemes.cues[0].t == 0

    def shape_at(t: float) -> str:
        return [c for c in visemes.cues if c.t <= t][-1].v

    assert [shape_at(t) for t in (0.5, 1.5, 2.5)] == ["aa", "aa", "aa"]
    assert [shape_at(t) for t in (0.95, 1.95, 2.97)] == ["sil", "sil", "sil"]
    assert len(expression.onsets_s) == 3 and all(abs(a - b) < 0.05 for a, b in zip(expression.onsets_s, (0.0, 1.0, 2.0)))
    voiced = [p for p in expression.pitch if p is not None]
    assert voiced and min(voiced) < 0 < max(voiced)                       # the melody moves around its median
    silent, _ = visemes_standin.analyse(np.zeros(audio.SR, dtype=np.float32), audio.SR)
    assert [c.v for c in silent.cues] == ["sil"]


# ---------------------------------------------------------------- separate and mix

def test_the_pass_through_separator_treats_the_input_as_the_vocal(sample):
    separator = build_separator("pass-through")
    assert isinstance(separator, PassThroughSeparator) and isinstance(separator, Separator) and separator.name == "pass-through"
    stems = separator.separate(sample[:8000], audio.SR)
    assert tuple(stems) == STEMS and np.array_equal(stems["vocals"], sample[:8000])
    assert all(len(stems[name]) == 8000 and not np.any(stems[name]) for name in ("drums", "bass", "other"))


def test_the_demucs_adapter_is_an_interface_only(sample):
    adapter = DemucsSeparator()
    assert isinstance(adapter, Separator) and adapter.available() is False and adapter.heavy is True
    with pytest.raises(NotImplementedError):
        adapter.separate(sample[:100], audio.SR)
    assert isinstance(build_separator("demucs"), PassThroughSeparator)    # asking for it falls back until it exists
    assert "torch" not in sys.modules and "demucs" not in sys.modules


def _tone(hz: float, n: int = 22050) -> np.ndarray:
    return (0.3 * np.sin(2 * np.pi * hz * np.arange(n) / audio.SR)).astype(np.float32)


def _level_at(x: np.ndarray, hz: float) -> float:
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(spectrum[int(round(hz * len(x) / audio.SR))])


def test_the_mix_follows_the_backing_the_maqam_allows():
    vocal = _tone(440.0)
    stems = {"vocals": vocal, "drums": _tone(100.0), "bass": _tone(60.0), "other": _tone(1000.0)}
    full, reduced = mix(vocal, stems, backing="full"), mix(vocal, stems, backing="reduced")
    assert len(full) == len(reduced) == len(vocal)
    assert _level_at(full, 1000.0) > 100 * _level_at(reduced, 1000.0)     # the harmony stem is muted in the reduced backing
    assert _level_at(reduced, 100.0) > 0.2 * _level_at(reduced, 440.0)    # drums and bass stay
    assert float(np.max(np.abs(full))) <= 0.9
    with_drone = mix(vocal, stems, backing="reduced", drone=_tone(220.0))
    assert _level_at(with_drone, 220.0) > 100 * _level_at(reduced, 220.0)
    alone = mix(vocal, PassThroughSeparator().separate(vocal, audio.SR))
    assert np.allclose(alone, vocal)                                      # silent stems: the mix is the vocal
    with pytest.raises(ValueError):
        mix(vocal, stems, backing="loud")
