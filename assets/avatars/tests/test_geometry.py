"""Checks on the generated characters that need no Blender: run with any Python that has NumPy and pytest."""
import importlib
import pathlib
import sys

import numpy as np
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from avatarlib.character import assemble, summary  # noqa: E402
from avatarlib.face import shape_key_names  # noqa: E402

PERSONAS = ("rashed", "layan", "zayn", "nova")
VISEMES = ("sil", "PP", "FF", "TH", "DD", "kk", "CH", "SS", "nn", "RR", "aa", "E", "I", "O", "U")


@pytest.fixture(scope="module", params=PERSONAS)
def built(request):
    character = importlib.import_module(request.param).CHARACTER
    return character, assemble(character)


def test_names_cover_the_contract():
    names = shape_key_names()
    assert [n for n in names if n.startswith("viseme_")] == [f"viseme_{v}" for v in VISEMES]
    for wanted in ("eyeBlinkLeft", "eyeBlinkRight", "browInnerUp", "mouthSmileLeft", "mouthSmileRight", "jawOpen"):
        assert wanted in names
    assert len(names) == len(set(names))


def test_meshes_are_sound(built):
    character, parts = built
    for part in parts.values():
        assert np.all(np.isfinite(part.verts))
        assert len(part.faces) == len(part.materials())
        total = sum(part.weights[b] for b in ("Chest", "Neck", "Head"))
        assert np.allclose(total, 1.0, atol=1e-6), f"{character.id}/{part.name}: bone weights do not sum to one"
        assert set(part.materials()) <= set(character.materials)
    assert not parts["Outfit"].keys
    assert set(parts["Face"].keys) == set(shape_key_names())


def test_size_and_place(built):
    _, parts = built
    lo = np.min([p.verts.min(axis=0) for p in parts.values()], axis=0)
    hi = np.max([p.verts.max(axis=0) for p in parts.values()], axis=0)
    assert -0.46 < lo[1] < -0.40 and 0.28 < hi[1] < 0.42          # hem to crown, metres
    assert abs(lo[0] + hi[0]) < 0.03                               # centred left to right
    assert hi[0] - lo[0] < 0.6


def test_shape_keys_move_the_right_places(built):
    character, parts = built
    face = parts["Face"]
    rest = face.verts

    def moved(key):
        return np.linalg.norm(face.keys[key] - rest, axis=1)

    assert moved("viseme_sil").max() < 1e-9
    for v in VISEMES[1:]:
        d = moved(f"viseme_{v}")
        assert 0.0008 < d.max() < 0.04, f"{character.id}: viseme_{v} moves {d.max():.4f} m at most"
        assert np.all(rest[d > 1e-5][:, 1] < 0.215), f"{character.id}: viseme_{v} reaches above the nose"
    # the open vowels open the mouth by different amounts
    assert moved("viseme_aa").max() > moved("viseme_E").max() > moved("viseme_I").max()
    # a blink stays on its own side and near the eye
    left, right = moved("eyeBlinkLeft"), moved("eyeBlinkRight")
    assert left.max() > 0.01 and right.max() > 0.01
    assert np.all(rest[left > 1e-6][:, 0] > 0) and np.all(rest[right > 1e-6][:, 0] < 0)
    assert np.all(np.abs(rest[left > 1e-6][:, 1] - 0.17) < 0.05)
    # brows move the brows only
    brow = moved("browInnerUp")
    assert 0.002 < brow.max() < 0.02 and np.all(rest[brow > 1e-6][:, 1] > 0.18)
    # a smile and its mirror image are mirror images
    a, b = face.keys["mouthSmileLeft"] - rest, face.keys["mouthSmileRight"] - rest
    assert abs(np.abs(a).sum() - np.abs(b).sum()) < 1e-3 * np.abs(a).sum()


def test_budget(built):
    character, parts = built
    info = summary(parts)
    vertices = sum(row["vertices"] for row in info.values())
    assert vertices < 40_000, f"{character.id}: {vertices} vertices"
