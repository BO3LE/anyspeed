"""The package offers exactly what docs/STUDIO_CONTRACT.md section 4 asks for."""
from __future__ import annotations

import inspect

import pytest

import maqam
from anyspeed_contracts import BACKINGS, MAQAM_IDS, MaqamSpec
from maqam import specs

P = inspect.Parameter


def _shape(fn):
    return [(p.name, p.kind, p.default) for p in inspect.signature(fn).parameters.values()]


def test_signatures_are_the_contracts():
    assert _shape(maqam.list_maqamat) == [("flavour", P.POSITIONAL_OR_KEYWORD, "nominal")]
    assert _shape(maqam.extract_pitch) == [("vocal", P.POSITIONAL_OR_KEYWORD, P.empty), ("sample_rate", P.POSITIONAL_OR_KEYWORD, P.empty),
                                           ("hop_s", P.KEYWORD_ONLY, 0.01)]
    assert _shape(maqam.detect_tonic) == [("pitch", P.POSITIONAL_OR_KEYWORD, P.empty)]
    assert _shape(maqam.segment_notes) == [("pitch", P.POSITIONAL_OR_KEYWORD, P.empty), ("tonic_hz", P.KEYWORD_ONLY, None)]
    assert _shape(maqam.retune) == [("vocal", P.POSITIONAL_OR_KEYWORD, P.empty), ("sample_rate", P.POSITIONAL_OR_KEYWORD, P.empty),
                                    ("maqam_id", P.POSITIONAL_OR_KEYWORD, P.empty), ("tonic_hz", P.KEYWORD_ONLY, None),
                                    ("flavour", P.KEYWORD_ONLY, "nominal"), ("pitch", P.KEYWORD_ONLY, None)]


def test_drone_has_the_contracts_shape_and_only_adds_keyword_options():
    # contract 1.1, section 4: drone(tonic_hz, duration_s, sample_rate, *, maqam=None, level=0.2); further keyword options allowed
    shape = _shape(maqam.drone)
    assert shape[:3] == [("tonic_hz", P.POSITIONAL_OR_KEYWORD, P.empty), ("duration_s", P.POSITIONAL_OR_KEYWORD, P.empty),
                         ("sample_rate", P.POSITIONAL_OR_KEYWORD, P.empty)]
    extras = {name: (kind, default) for name, kind, default in shape[3:]}
    assert extras["maqam"] == (P.KEYWORD_ONLY, None) and extras["level"] == (P.KEYWORD_ONLY, 0.2)
    assert all(kind is P.KEYWORD_ONLY and default is not P.empty for kind, default in extras.values())
    tone = maqam.drone(146.83, 0.5, 44100, maqam=maqam.list_maqamat()[2], level=0.2)
    assert tone.dtype.name == "float32" and tone.ndim == 1 and len(tone) == 22050
    assert abs(float(abs(tone).max()) - 0.2) < 1e-6


def test_list_maqamat_is_the_five_in_contract_order():
    rows = maqam.list_maqamat()
    assert [m.id for m in rows] == list(MAQAM_IDS)
    assert all(isinstance(m, MaqamSpec) and m.flavour == "nominal" and m.backing in BACKINGS for m in rows)
    # a spec survives the trip through JSON that GET /v1/maqamat will give it
    assert [MaqamSpec.from_dict(m.to_dict()) for m in rows] == rows


def test_nominal_tables_and_backing_are_the_roadmaps():
    table = {m.id: (m.degrees_cents, m.backing) for m in maqam.list_maqamat("nominal")}
    assert table == {
        "nahawand": ((0, 200, 300, 500, 700, 800, 1100), "full"),
        "hijaz": ((0, 100, 400, 500, 700, 800, 1000), "full"),
        "rast": ((0, 200, 350, 500, 700, 900, 1050), "reduced"),
        "bayati": ((0, 150, 300, 500, 700, 800, 1000), "reduced"),
        "saba": ((0, 150, 300, 400, 700, 800, 1000), "reduced"),
    }


def test_every_flavour_gives_five_valid_specs_with_a_source():
    assert set(maqam.flavours()) >= {"nominal", "egyptian", "syrian"}
    for flavour in maqam.flavours():
        rows = maqam.list_maqamat(flavour)
        assert [m.id for m in rows] == list(MAQAM_IDS)
        for m in rows:
            assert len(m.degrees_cents) == 7                 # MaqamSpec itself checks 0 first, rising, below 1200
            assert m.flavour in maqam.flavours()
            assert specs.source_of(m.id, flavour)


def test_regional_flavours_are_not_on_the_quarter_tone_grid():
    # the point of a flavour: Rast's third is not 350 and differs between Egypt and Syria
    rast = {f: specs.get_maqam("rast", f).degrees_cents[2] for f in ("nominal", "egyptian", "syrian")}
    assert rast["egyptian"] < rast["nominal"] < rast["syrian"]
    assert specs.get_maqam("bayati", "egyptian").degrees_cents[1] < 150


def test_a_flavour_that_lacks_a_maqam_says_where_its_table_came_from():
    assert specs.get_maqam("hijaz", "early-20c").flavour == "early-20c"
    assert specs.get_maqam("rast", "early-20c").flavour == "egyptian"
    assert specs.get_maqam("saba", "syrian").flavour == "egyptian"


def test_unknown_names_are_refused():
    with pytest.raises(KeyError):
        maqam.list_maqamat("martian")
    with pytest.raises(KeyError):
        specs.get_maqam("ajam")
    with pytest.raises(ValueError):
        maqam.retune([0.0] * 16000, 16000, "ajam")
    with pytest.raises(KeyError):
        maqam.retune([0.0] * 16000, 16000, "rast", flavour="martian")


def test_source_modes_cover_western_and_maqam_sources():
    modes = specs.source_modes()
    assert set(modes) == {"major", "minor", *MAQAM_IDS}
    # the raised seventh of a minor song is still its seventh degree
    assert (1100.0, 6) in modes["minor"].candidates()
