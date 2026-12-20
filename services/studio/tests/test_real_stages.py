"""The Studio with the real maqam engine (packages/maqam) and the real viseme analyser (packages/visemes).

Skipped when either package is not installed next to the Studio. The rest of the suite hides them
and tests the stand-ins (``stand_in_stages`` in conftest.py), so both states are covered on a
machine that has the packages, and the suite still passes on one that has not.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

pytestmark = pytest.mark.real_stages
maqam = pytest.importorskip("maqam")
visemes = pytest.importorskip("visemes")

from anyspeed_contracts import MAQAM_IDS, VISEME_IDS, ExpressionTrack, Performance, PitchTrack, VisemeTrack  # noqa: E402

from studio import audio  # noqa: E402
from studio.app import build_studio  # noqa: E402
from studio.pipeline import PerformanceRequest, run_performance  # noqa: E402
from studio.provenance import StudioPerformance  # noqa: E402
from studio.stages import load_maqam, load_visemes  # noqa: E402
from studio.standins import maqam_standin  # noqa: E402

from .test_api import make, serve  # noqa: E402

SECONDS = 3.0


def perform(studio, personas, number: int, **kwargs):
    request = PerformanceRequest(persona=personas.get("rashed").persona, source={"kind": "sample"}, duration_s=SECONDS,
                                 provider="mock", **kwargs)
    return run_performance(studio, request, f"{number:032x}", lambda stage: None)


def sung(settings, performance) -> np.ndarray:
    return audio.load_vocal(settings.performances_dir / performance.id / performance.audio_url)


def test_the_real_packages_are_picked_up_and_named(settings):
    assert not load_maqam().is_stand_in and load_maqam().impl is maqam
    assert not load_visemes().is_stand_in and load_visemes().impl is visemes
    with serve(settings) as client:
        stages = client.get("/health").json()["stages"]
    assert stages["maqam"] == stages["pitch"] == f"maqam {maqam.__version__}"
    assert stages["visemes"] == f"visemes {visemes.__version__}"


def test_every_maqam_of_the_contract_is_applied_and_named(settings):
    studio, personas, _ = build_studio(settings)
    plain = perform(studio, personas, 1)
    assert plain.maqam_id is None and plain.warnings == ()
    reduced = {spec.id for spec in maqam.list_maqamat() if spec.backing == "reduced"}
    assert reduced                                                             # at least one maqam is mixed over a drone
    for number, maqam_id in enumerate(MAQAM_IDS, start=2):
        performance = perform(studio, personas, number, maqam_id=maqam_id)
        assert performance.maqam_id == maqam_id                               # retuned, so the manifest says so
        assert maqam_standin.NOT_RETUNED not in performance.warnings
        assert not any("drone" in warning.lower() for warning in performance.warnings)     # the drone was made where one is due
        retuned, original = sung(settings, performance), sung(settings, plain)
        assert len(retuned) == len(original) == int(SECONDS * audio.SR)
        assert not np.allclose(retuned, original, atol=1e-4)                  # the notes moved
        on_disk = json.loads((settings.performances_dir / performance.id / "performance.json").read_text())
        assert StudioPerformance.from_dict(on_disk) == performance and on_disk["maqam_id"] == maqam_id


def test_the_engines_warnings_reach_the_performance_and_a_given_tonic_settles_them(settings):
    studio, personas, _ = build_studio(settings)
    guessed = perform(studio, personas, 1, maqam_id="rast")
    assert guessed.warnings and all(isinstance(warning, str) and warning for warning in guessed.warnings)
    assert any("tonic" in warning.lower() for warning in guessed.warnings)    # the engine says which tonic it assumed
    given = perform(studio, personas, 2, maqam_id="rast", tonic_hz=220.0)
    assert given.maqam_id == "rast" and not any("tonic" in warning.lower() for warning in given.warnings)
    assert not np.allclose(sung(settings, given), sung(settings, guessed), atol=1e-4)      # another tonic, other notes


def test_the_real_analyser_writes_tracks_the_contract_accepts(settings):
    studio, personas, _ = build_studio(settings)
    performance = perform(studio, personas, 1, maqam_id="bayati")
    folder = settings.performances_dir / performance.id
    track = VisemeTrack.from_dict(json.loads((folder / performance.visemes_url).read_text()))
    expression = ExpressionTrack.from_dict(json.loads((folder / performance.expression_url).read_text()))
    pitch = PitchTrack.from_dict(json.loads((folder / performance.pitch_url).read_text()))
    assert track.duration_s == SECONDS and {cue.v for cue in track.cues} <= set(VISEME_IDS)
    assert any(cue.v != "sil" for cue in track.cues)                           # the mouth opens on the sung notes
    assert [cue.t for cue in track.cues] == sorted(cue.t for cue in track.cues)
    assert abs(len(expression.energy) - SECONDS / expression.hop_s) <= 1      # one value per hop, give or take the end point
    assert abs(pitch.duration_s - SECONDS) < 0.02


def test_a_maqam_asked_for_over_http_comes_back_set(settings):
    with serve(settings) as client:
        job = make(client, provider="mock", maqam_id="hijaz", tonic_hz=220.0)
        assert job["status"] == "done" and job["performance"]["maqam_id"] == "hijaz"
        assert client.get(f"/v1/performances/{job['id']}").json() == job
