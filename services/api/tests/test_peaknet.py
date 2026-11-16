import os

import numpy as np
import pytest

from anyspeed.peaknet import NPEAKS, PeakNetFP, extract_peaks, melspectrogram, segment_audio
from anyspeed.peaknet.search import PeakNetConfig, fit_line

from conftest import WEIGHTS, synth_track

FS = 8000


def test_segmentation_follows_the_authors_rule():
    assert segment_audio(np.ones(3000, np.float32)).shape == (1, 8000)          # short clip: one padded segment
    assert segment_audio(np.ones(8000, np.float32)).shape == (1, 8000)
    assert segment_audio(np.ones(30 * FS, np.float32)).shape == (59, 8000)      # 30 s -> 59 segments, hop 0.5 s
    assert segment_audio(np.ones(12001, np.float32)).shape == (2, 8000)


def test_melspectrogram_range_and_shape():
    mel = melspectrogram(segment_audio(synth_track(1, 4.0)))
    assert mel.shape == (7, 256, 32) and mel.dtype == np.float32
    assert mel.min() >= 0.0 and np.allclose(mel.max(axis=(1, 2)), 1.0)           # each segment normalised to its own max


def test_peaks_are_sorted_by_amplitude_and_normalised():
    pts = extract_peaks(melspectrogram(segment_audio(synth_track(2, 3.0))))
    assert pts.shape == (5, NPEAKS, 3)
    assert pts.min() >= 0.0 and pts.max() <= 1.0
    assert np.all(np.diff(pts[:, :, 2], axis=1) <= 1e-7)


def test_few_peaks_are_tiled():
    mel = np.zeros((1, 256, 32), np.float32)
    mel[0, 10, 5], mel[0, 100, 20], mel[0, 200, 30] = 1.0, 0.5, 0.25
    pts = extract_peaks(mel)[0]
    assert np.allclose(pts[:3, 2], [1.0, 0.5, 0.25])
    assert np.allclose(pts[3:6], pts[:3]) and np.allclose(pts[255], pts[0])      # 256 = 85 * 3 + 1


@pytest.fixture(scope="module")
def model():
    if not os.path.exists(WEIGHTS):
        pytest.skip("weights missing")
    return PeakNetFP.load(WEIGHTS)


def test_model_matches_the_paper_size(model):
    assert model.n_params == 169_296                    # "169k trainable parameters" (Sec. 4.2)


def test_embeddings_are_unit_vectors_and_batch_independent(model):
    pts = extract_peaks(melspectrogram(segment_audio(synth_track(3, 6.0))))
    a = model.embed(pts, batch=64)
    b = model.embed(pts, batch=3)
    assert a.shape == (11, 128)
    assert np.allclose(np.linalg.norm(a, axis=1), 1.0, atol=1e-5)
    assert np.allclose(a, b, atol=1e-5)


def test_same_audio_is_closer_than_different_audio(model):
    x, other = synth_track(4, 6.0), synth_track(5, 6.0)
    noisy = x + 0.02 * np.random.default_rng(0).standard_normal(len(x)).astype(np.float32)
    e = lambda s: model.embed(extract_peaks(melspectrogram(segment_audio(s))))
    same = np.sum(e(x) * e(noisy), axis=1).mean()
    diff = np.sum(e(x) * e(other), axis=1).mean()
    assert same > 0.8 and same > diff + 0.3


@pytest.mark.parametrize("speed,offset", [(1.0, 4.0), (0.5, 10.0), (0.75, 0.0), (1.35, 2.5), (2.0, 1.0)])
def test_fit_line_recovers_speed_and_offset(speed, offset):
    """A ridge of similarity along t_song = speed * t_query + offset must be found."""
    n, length = 19, 59
    rng = np.random.default_rng(42)
    sim = 0.15 + 0.05 * rng.standard_normal((n, length))
    j_true = (speed * np.arange(n) * 0.5 + offset) / 0.5
    for i in range(n):
        for j in range(length):
            sim[i, j] += 0.7 * np.exp(-0.5 * ((j - j_true[i]) / 0.8) ** 2)
    fit = fit_line(sim.astype(np.float32), 0.5, PeakNetConfig())
    assert abs(fit["speed"] - speed) < 0.04 * speed
    assert abs(fit["offset_s"] - offset) < 0.3
    assert fit["score"] > 0.6


def test_fit_line_short_clips_report_no_speed():
    sim = np.random.default_rng(0).random((3, 59)).astype(np.float32)
    assert fit_line(sim, 0.5, PeakNetConfig())["speed"] is None
    assert fit_line(sim[:1], 0.5, PeakNetConfig())["speed"] is None
