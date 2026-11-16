import numpy as np

from anyspeed.classic import DT_BITS, F_BITS, ClassicIndex, confidence, constellation, fingerprint, hashes_from_peaks

FS = 8000


def test_constellation_respects_density_and_is_time_sorted(library):
    t, f = constellation(library[0])
    assert len(t) > 50
    assert np.all(np.diff(t) >= 0)
    per_second = np.bincount((t / 31.25).astype(int))
    assert per_second.max() <= 24                      # the density criterion
    assert f.min() >= 12 and f.max() < 1 << F_BITS


def test_hash_layout_and_fan_out():
    t = np.array([0, 2, 5, 9, 200], dtype=np.int32)
    f = np.array([100, 110, 120, 130, 140], dtype=np.int32)
    h, t1 = hashes_from_peaks(t, f)
    dt = h & ((1 << DT_BITS) - 1)
    f2 = (h >> DT_BITS) & ((1 << F_BITS) - 1)
    f1 = h >> (F_BITS + DT_BITS)
    assert set(zip(f1.tolist(), f2.tolist(), dt.tolist())) == {
        (100, 110, 2), (100, 120, 5), (100, 130, 9), (110, 120, 3), (110, 130, 7), (120, 130, 4)}
    assert 200 not in t1                                # the far peak is outside every target zone
    assert np.all((dt >= 1) & (dt <= 63))


def test_silence_has_no_fingerprint():
    h, _, t, _ = fingerprint(np.zeros(5 * FS, np.float32))
    assert len(h) == 0 and len(t) == 0


def test_index_is_sorted_by_hash(library):
    idx = ClassicIndex.build(library)
    assert np.all(np.diff(idx.hashes.astype(np.int64)) >= 0)
    assert idx.n_tracks == len(library)


def test_identifies_noisy_excerpt_with_offset(library):
    idx = ClassicIndex.build(library)
    rng = np.random.default_rng(1)
    for track in (0, 3, 5):
        start = 5 * FS + 1234                           # not aligned to the frame grid
        clip = library[track][start : start + 8 * FS].copy()
        clip += 0.05 * rng.standard_normal(len(clip)).astype(np.float32)
        r = idx.match(clip, debug=True)
        assert r["candidates"][0][0] == track
        assert r["score"] >= 20
        assert abs(r["offset_frames"] * 0.032 - start / FS) < 0.07
        assert len(r["debug"]["matches"]) > 0 and sum(r["debug"]["histogram"]["counts"]) > 0


def test_unrelated_audio_scores_low(library):
    idx = ClassicIndex.build(library)
    from conftest import synth_track

    r = idx.match(synth_track(999, 8.0))
    assert r["score"] < idx.cfg.threshold


def test_confidence_is_half_at_threshold():
    assert abs(confidence(10, 10) - 0.5) < 1e-9
    assert confidence(0, 10) == 0.0 and confidence(100, 10) > 0.99
