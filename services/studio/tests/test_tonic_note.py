"""Contract 1.3: a performance request may name its tonic as a note instead of in Hz."""
from __future__ import annotations

import pytest

from anyspeed_contracts import TONIC_NOTES, tonic_note_hz
from studio.app import build_studio, parse_performance_request
from studio.errors import StudioError

SAMPLE = {"kind": "sample"}


@pytest.fixture
def parse(settings):
    studio, personas, _ = build_studio(settings)
    return lambda **body: parse_performance_request({"persona_id": "rashed", "source": SAMPLE, "maqam_id": "rast", **body}, studio, personas)


def test_a_named_tonic_becomes_its_frequency(parse):
    assert abs(parse(tonic_note="D").tonic_hz - 146.83) < 0.01
    assert parse(tonic_note="Db").tonic_hz == parse(tonic_note="C#").tonic_hz
    for name in TONIC_NOTES:
        assert parse(tonic_note=name).tonic_hz == tonic_note_hz(name)
    assert parse().tonic_hz is None                                  # nothing named: the engine finds it
    assert parse(tonic_note=None, tonic_hz=220).tonic_hz == 220.0


@pytest.mark.parametrize("body", [{"tonic_note": "H"}, {"tonic_note": "D4"}, {"tonic_note": 2}, {"tonic_note": ""},
                                  {"tonic_note": "D", "tonic_hz": 146.83}])
def test_a_bad_or_doubled_tonic_is_refused(parse, body):
    with pytest.raises(StudioError) as caught:
        parse(**body)
    assert caught.value.code == "bad_request"
