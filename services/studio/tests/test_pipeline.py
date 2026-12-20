"""The pipeline and its replaceable stages."""
from __future__ import annotations

import dataclasses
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
from studio.provenance import StudioPerformance
from studio.pipeline import STAGE_NAMES, PerformanceRequest, run_performance
from studio.separate import STEMS, DemucsSeparator, PassThroughSeparator, Separator, build_separator, label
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
    assert sorted(p.name for p in folder.iterdir()) == ["audio.wav", "expression.json", "original.wav", "performance.json", "pitch.json",
                                                        "visemes.json"]
    on_disk = json.loads((folder / "performance.json").read_text())
    Performance.from_dict(on_disk)                                        # a contract reader takes it as it is
    manifest = StudioPerformance.from_dict(on_disk)
    assert manifest == performance and manifest.provenance["label"] == "mock"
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
    assert performance.warnings == (maqam_standin.NOT_RETUNED,)           # and the manifest says why, in words
    assert json.loads((settings.performances_dir / ID / "performance.json").read_text())["warnings"] == [maqam_standin.NOT_RETUNED]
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


DRONE_HZ = 98.0


def _with_drone(module: types.ModuleType, calls: list, *, fail: bool = False) -> types.ModuleType:
    """Add the contract's optional ``maqam.drone`` (section 4) to the fake package."""
    def drone(tonic_hz, duration_s, sample_rate, *, maqam=None, level=0.2):
        calls.append((tonic_hz, duration_s, sample_rate, maqam.id if maqam is not None else None))
        if fail:
            raise RuntimeError("no drone today")
        t = np.arange(int(round(duration_s * sample_rate))) / sample_rate
        return (level * np.sin(2 * np.pi * DRONE_HZ * t)).astype(np.float32)

    module.drone = drone
    return module


def _level_of(folder, hz: float) -> float:
    x = audio.load_vocal(folder / "audio.wav").astype(np.float64)
    t = np.arange(len(x)) / audio.SR
    return float(abs(np.sum(x * np.exp(-2j * np.pi * hz * t))) / len(x))


def test_a_reduced_backing_gets_the_engines_drone(settings, monkeypatch):
    calls: list = []
    monkeypatch.setitem(sys.modules, "maqam", _with_drone(_fake_maqam_package(), calls))
    studio, personas, _ = build_studio(settings)
    rast, _ = perform(studio, personas, "1" * 32, provider="mock", maqam_id="rast", tonic_hz=196.0)        # backing: reduced
    assert calls == [(196.0, 3.0, audio.SR, "rast")]                      # the contract's arguments, nothing more
    assert rast.warnings == ()
    nahawand, _ = perform(studio, personas, "2" * 32, provider="mock", maqam_id="nahawand", tonic_hz=196.0)   # backing: full
    assert len(calls) == 1 and nahawand.warnings == ()                    # no drone under a full backing
    with_drone = _level_of(settings.performances_dir / ("1" * 32), DRONE_HZ)
    without = _level_of(settings.performances_dir / ("2" * 32), DRONE_HZ)
    assert with_drone > 20 * max(without, 1e-9)                           # the drone is in the first mix and not in the second


def test_a_missing_or_failing_drone_costs_a_warning_not_the_performance(settings, monkeypatch):
    monkeypatch.setitem(sys.modules, "maqam", _fake_maqam_package())      # an engine without the optional drone
    studio, personas, _ = build_studio(settings)
    plain, _ = perform(studio, personas, "3" * 32, provider="mock", maqam_id="rast")
    assert plain.maqam_id == "rast" and plain.warnings == ("The maqam engine offers no drone, so the mix has none.",)
    calls: list = []
    monkeypatch.setitem(sys.modules, "maqam", _with_drone(_fake_maqam_package(), calls, fail=True))
    studio, personas, _ = build_studio(settings)
    failed, _ = perform(studio, personas, "4" * 32, provider="mock", maqam_id="rast")
    assert len(calls) == 1 and failed.maqam_id == "rast"
    assert failed.warnings == ("The drone could not be made, so the mix has none.",)


def test_the_engines_own_warnings_reach_the_manifest(settings, monkeypatch):
    module = _fake_maqam_package()
    real_retune = module.retune

    def retune(vocal, sample_rate, maqam_id, **kwargs):
        result = real_retune(vocal, sample_rate, maqam_id, **kwargs)
        result.warnings.extend(["The tonic was hard to find.", "The tonic was hard to find.", "  "])
        return result

    module.retune = retune
    monkeypatch.setitem(sys.modules, "maqam", module)
    studio, personas, _ = build_studio(settings)
    performance, _ = perform(studio, personas, provider="mock", maqam_id="hijaz")
    assert performance.warnings == ("The tonic was hard to find.",)       # once, and no empty lines


def test_asking_for_live_and_not_getting_it_is_said_in_words(settings, fake):
    studio, personas, _ = build_studio(settings)                          # live conversion is off
    quiet, _ = perform(studio, personas, "5" * 32)                        # did not ask for live: local is what was asked for
    assert quiet.origin == "local" and quiet.warnings == ()
    asked, _ = perform(studio, personas, "6" * 32, allow_live=True)
    assert asked.origin == "local" and len(asked.warnings) == 1
    assert asked.warnings[0].startswith("ElevenLabs was not used (live_disabled):") and "local-dsp" in asked.warnings[0]
    fake.fail = "copyright"
    studio, personas, _ = build_studio(live(settings, fake), as_real)
    refused, _ = perform(studio, personas, "7" * 32, allow_live=True)
    assert refused.origin == "local" and refused.warnings[0].startswith("ElevenLabs was not used (copyrighted_material):")
    fake.fail = None
    fine, _ = perform(studio, personas, "8" * 32, allow_live=True)
    assert fine.origin == "live" and fine.warnings == ()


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

def test_the_pass_through_separator_treats_the_input_as_the_vocal(settings, sample):
    import dataclasses
    separator = build_separator(dataclasses.replace(settings, separator="pass-through"))
    assert isinstance(separator, PassThroughSeparator) and isinstance(separator, Separator) and separator.name == "pass-through"
    assert separator.separates is False and separator.heavy is False
    stems = separator.separate(sample[:8000], audio.SR)
    assert tuple(stems) == STEMS and np.array_equal(stems["vocals"], sample[:8000])
    assert all(len(stems[name]) == 8000 and not np.any(stems[name]) for name in ("drums", "bass", "other"))


def test_demucs_is_the_song_separator_and_says_so_only_when_installed(settings, sample):
    separator = build_separator(settings)                                 # STUDIO_SEPARATOR=auto, nothing installed
    assert isinstance(separator, DemucsSeparator) and isinstance(separator, Separator)
    assert (separator.name, separator.heavy, separator.separates, separator.available()) == ("demucs htdemucs", True, True, False)
    assert "separation environment is not installed" in separator.unavailable_reason()
    assert label(separator) == "pass-through"                             # what /health reports until it is installed
    assert "torch" not in sys.modules and "demucs" not in sys.modules     # the Studio itself never imports them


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


def test_the_residue_of_a_muted_backing_is_not_turned_into_noise():
    """A voice and a piano: without the harmony stem only separation residue is left, 60 dB down."""
    vocal, residue = _tone(440.0), 0.001 * _tone(100.0)
    stems = {"vocals": vocal, "drums": residue, "bass": np.zeros_like(vocal), "other": 0.3 * _tone(1000.0)}
    reduced = mix(vocal, stems, backing="reduced")
    assert _level_at(reduced, 100.0) < 0.003 * _level_at(reduced, 440.0)  # it stays where it was, not 3 dB under the vocal
    assert np.isclose(audio.rms(reduced), audio.rms(vocal), rtol=0.01)    # and the vocal keeps its level
    # The balance is the recording's own: a vocal that comes back twice as loud takes its backing with it.
    full, louder = mix(0.5 * vocal, stems), mix(vocal, stems)
    assert np.isclose(_level_at(louder, 1000.0) / _level_at(louder, 440.0), _level_at(full, 1000.0) / _level_at(full, 440.0), rtol=0.01)


# ---------------------------------------------------------------- contract 1.2: the original excerpt

def test_the_original_excerpt_is_written_next_to_the_performance(settings, sample):
    studio, personas, _ = build_studio(settings)
    performance, _ = perform(studio, personas, provider="mock", start_s=2.0, duration_s=3.0)
    folder = settings.performances_dir / ID
    assert performance.original_url == "original.wav"
    assert json.loads((folder / "performance.json").read_text())["original_url"] == "original.wav"
    original = audio.load_vocal(folder / "original.wav")
    assert len(original) == len(audio.load_vocal(folder / "audio.wav")) == 3 * audio.SR           # the same seconds as the performance
    assert np.max(np.abs(original - sample[2 * audio.SR: 5 * audio.SR])) < 2 / 32768              # the source as it was (16-bit)

    as_mp3 = dataclasses.replace(settings, output_format="mp3")
    studio, personas, _ = build_studio(as_mp3)
    performance, _ = perform(studio, personas, performance_id="e" * 32, provider="mock")
    assert (performance.audio_url, performance.original_url) == ("audio.mp3", "original.mp3")     # the same format as the performance
    assert abs(audio.duration_of(as_mp3.performances_dir / ("e" * 32) / "original.mp3") - 3.0) < 0.1


def test_a_performance_stands_when_its_original_cannot_be_written(settings, monkeypatch):
    real_write = audio.write_wav

    def write(path, x, *args, **kwargs):
        if str(path).endswith("original.wav"):
            raise OSError("disk full")
        return real_write(path, x, *args, **kwargs)

    monkeypatch.setattr(audio, "write_wav", write)
    studio, personas, _ = build_studio(settings)
    performance, _ = perform(studio, personas, provider="mock")
    folder = settings.performances_dir / ID
    assert performance.original_url is None and not (folder / "original.wav").exists() and (folder / "audio.wav").is_file()
    assert any("nothing to compare" in warning for warning in performance.warnings)
