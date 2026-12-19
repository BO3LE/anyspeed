"""The two providers that cost nothing: the mock and the local timbre change."""
from __future__ import annotations

import numpy as np

from anyspeed_contracts import PROVIDERS, VoiceProvider

from studio import audio
from studio.ledger import Ledger
from studio.personas import PersonaStore
from studio.providers import LocalDspProvider, MockProvider, build_providers
from studio.providers.local_dsp import change_timbre, transpose
from studio.sources import sample_notes
from studio.standins.maqam_standin import extract_pitch


def _centroid(x: np.ndarray) -> float:
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    frequency = np.fft.rfftfreq(len(x), 1 / audio.SR)
    return float(np.sum(frequency * spectrum) / np.sum(spectrum))


def _median_f0(x: np.ndarray) -> float:
    f0 = np.array(extract_pitch(x, audio.SR).f0_hz)
    return float(np.median(f0[f0 > 0]))


def test_every_provider_follows_the_contract_protocol(settings, tmp_path):
    store = PersonaStore(settings.personas_dir)
    ledger = Ledger(tmp_path / "l.sqlite3", month_cap=10, live_reserve=0)
    providers = build_providers(settings, store, ledger)
    assert set(providers) == set(PROVIDERS)
    for name, provider in providers.items():
        assert isinstance(provider, VoiceProvider) and provider.name == name
    assert providers["local-dsp"].estimate_credits(15) == 0 and providers["mock"].estimate_credits(15) == 0
    assert providers["seed-vc"].available() is False and "GPL" in providers["seed-vc"].unavailable_reason()
    assert providers["elevenlabs"].available() is False              # off by default


def test_the_mock_is_deterministic_free_and_labelled_mock(settings, vocal_path, tmp_path):
    store = PersonaStore(settings.personas_dir)
    provider = MockProvider(store, tmp_path / "work")
    rashed, nova = store.get("rashed").persona, store.get("nova").persona
    one = provider.convert(vocal_path, rashed, seed=7)
    two = provider.convert(vocal_path, rashed, seed=7)
    assert (one.provider, one.origin, one.credits_estimated, one.credits_charged) == ("mock", "mock", 0, 0)
    assert one.cache_key == two.cache_key
    a, b = audio.load_vocal(one.audio_path), audio.load_vocal(two.audio_path)
    assert np.array_equal(a, b) and len(a) == 2 * audio.SR
    other = provider.convert(vocal_path, nova, seed=7)
    assert other.cache_key != one.cache_key
    assert not np.array_equal(audio.load_vocal(other.audio_path), a)  # the personas can be told apart
    assert provider.convert(vocal_path, rashed, seed=8).cache_key != one.cache_key


def test_the_local_provider_is_labelled_local_and_keeps_length_and_level(settings, vocal_path, tmp_path):
    store = PersonaStore(settings.personas_dir)
    provider = LocalDspProvider(store, tmp_path / "work")
    rashed = store.get("rashed").persona
    result = provider.convert(vocal_path, rashed, seed=0)
    assert (result.provider, result.origin, result.credits_estimated, result.credits_charged) == ("local-dsp", "local", 0, 0)
    assert result.model == "stft-formant/1" and result.voice_id is None
    source, out = audio.load_vocal(vocal_path), audio.load_vocal(result.audio_path)
    assert len(out) == len(source)
    assert abs(audio.rms(out) - audio.rms(source)) < 0.02 * audio.rms(source)
    assert audio.rms(out - source) > 0.05 * audio.rms(source)         # it did change the sound
    again = provider.convert(vocal_path, rashed, seed=0)
    assert np.array_equal(audio.load_vocal(again.audio_path), out)    # and it is deterministic
    assert provider.readiness(rashed) == (True, None)


def test_the_formant_ratio_moves_the_colour_not_the_melody(sample):
    start, end, f0 = sample_notes()[4]                                # one held note of the test tone
    note = sample[int(start * audio.SR): int(end * audio.SR)]
    darker = change_timbre(note, formant_ratio=0.85)
    brighter = change_timbre(note, formant_ratio=1.15)
    assert _centroid(darker) < _centroid(note) < _centroid(brighter)
    for version in (darker, brighter):
        assert abs(_median_f0(version) - f0) < 0.01 * f0              # the pitch stays where it was


def test_the_tilt_makes_the_voice_warmer_or_brighter(sample):
    note = sample[: audio.SR]
    assert _centroid(change_timbre(note, tilt_db_per_octave=-3.0)) < _centroid(note) < _centroid(change_timbre(note, tilt_db_per_octave=3.0))


def test_transposing_moves_the_pitch_and_keeps_the_length(sample):
    start, end, f0 = sample_notes()[4]
    note = sample[int(start * audio.SR): int(end * audio.SR)]
    up = transpose(note, 12.0)
    assert len(up) == len(note)
    assert abs(_median_f0(up.astype(np.float32)) - 2 * f0) < 0.02 * 2 * f0
    kept = change_timbre(note, pitch_semitones=-12.0, formant_ratio=1.0)
    assert abs(_median_f0(kept) - f0 / 2) < 0.02 * f0


def test_silence_and_empty_input_do_not_break_the_local_provider():
    assert len(change_timbre(np.zeros(0, dtype=np.float32), formant_ratio=0.9)) == 0
    quiet = change_timbre(np.zeros(8000, dtype=np.float32), formant_ratio=0.9, tilt_db_per_octave=1.0)
    assert len(quiet) == 8000 and not np.any(np.isnan(quiet)) and float(np.max(np.abs(quiet))) == 0.0


def test_a_persona_without_local_settings_is_not_ready(settings, tmp_path):
    import json
    path = settings.personas_dir / "zayn" / "voice.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["providers"]["local-dsp"]
    path.write_text(json.dumps(data), encoding="utf-8")
    store = PersonaStore(settings.personas_dir)
    ready, reason = LocalDspProvider(store, tmp_path / "work").readiness(store.get("zayn").persona)
    assert ready is False and "local-dsp" in reason


def test_the_stand_in_pitch_tracker_follows_the_test_tones_through_every_personas_colour(settings):
    """Measured, not assumed: each of the 16 known notes, for both tones and all four local settings."""
    from studio.sources import synthesize_sample
    store = PersonaStore(settings.personas_dir)
    colours = [dict(formant_ratio=1.0)] + [
        {k: float(v) for k, v in store.voice_entry(p, "local-dsp").items()} for p in ("rashed", "layan", "zayn", "nova")]
    for sample_id in ("studio-scale", "studio-phrase"):
        tone = synthesize_sample(sample_id)
        for colour in colours:
            track = extract_pitch(change_timbre(tone, **colour), audio.SR)
            f0 = np.array(track.f0_hz)
            for start, end, expected in sample_notes(sample_id):
                held = f0[int((start + 0.1) / track.hop_s): int((end - 0.1) / track.hop_s)]
                assert abs(np.median(held[held > 0]) - expected) < 0.02 * expected, (sample_id, colour, expected)
            gaps = [f0[int((end + 0.03) / track.hop_s): int((end + 0.09) / track.hop_s)] for _, end, _ in sample_notes(sample_id)]
            assert sum(int(np.count_nonzero(g)) for g in gaps) <= 2          # the gaps between notes are unvoiced
