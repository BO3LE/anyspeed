"""Audio helpers: resampling, decoding, alignment."""
from __future__ import annotations

import io

import numpy as np
import pytest
import soundfile as sf

from studio import audio


def _peak_hz(x: np.ndarray, rate: int) -> float:
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.argmax(spectrum) * rate / len(x))


@pytest.mark.parametrize("rate_in, rate_out", [(48000, 44100), (22050, 44100), (44100, 16000)])
def test_resampling_keeps_pitch_length_and_level(rate_in, rate_out):
    t = np.arange(rate_in) / rate_in
    tone = 0.5 * np.sin(2 * np.pi * 1000.0 * t)
    out = audio.resample(tone, rate_in, rate_out)
    assert len(out) == rate_out
    assert abs(_peak_hz(out, rate_out) - 1000.0) <= 1.0
    middle = out[rate_out // 4: 3 * rate_out // 4]
    assert abs(audio.rms(middle) - 0.5 / np.sqrt(2)) < 0.005


def test_downsampling_removes_what_the_new_rate_cannot_hold():
    t = np.arange(44100) / 44100
    above_nyquist = 0.5 * np.sin(2 * np.pi * 12000.0 * t)              # 16 kHz audio ends at 8 kHz
    out = audio.resample(above_nyquist, 44100, 16000)
    assert audio.rms(out[2000:-2000]) < 0.005


def test_decoding_reads_wav_and_mp3_and_refuses_noise(tmp_path, sample):
    clip = sample[: audio.SR]
    wav, mp3 = tmp_path / "a.wav", tmp_path / "a.mp3"
    audio.write_wav(wav, clip)
    audio.write_mp3(mp3, clip)
    for path in (wav, mp3):
        decoded = audio.load_vocal(path)
        assert decoded.dtype == np.float32 and decoded.ndim == 1
        assert abs(len(decoded) - len(clip)) < 0.06 * audio.SR         # an MP3 carries a little padding
    stereo = io.BytesIO()
    sf.write(stereo, np.stack([clip, clip], axis=1), 22050, format="WAV")
    assert len(audio.load_vocal(stereo.getvalue())) == 2 * len(clip)   # stereo at 22,050 Hz becomes mono at 44,100 Hz
    with pytest.raises(audio.AudioError):
        audio.decode(b"definitely not audio" * 50)


def test_the_same_file_always_hashes_the_same(tmp_path, sample):
    a, b = tmp_path / "a.wav", tmp_path / "b.wav"
    audio.write_wav(a, sample[:20000])
    audio.write_wav(b, sample[:20000])
    assert audio.file_sha256(a) == audio.file_sha256(b)
    audio.write_wav(b, sample[:20001])
    assert audio.file_sha256(a) != audio.file_sha256(b)


def _first_sound(x: np.ndarray) -> int:
    return int(np.argmax(np.abs(x) > 0.05))


def test_a_late_vocal_is_moved_back_onto_the_original(sample):
    reference = sample[: 3 * audio.SR]
    for delay_s in (0.040, 0.012, 0.130):
        delay = int(delay_s * audio.SR)
        late = np.concatenate([np.zeros(delay, dtype=np.float32), reference])
        assert _first_sound(late) - _first_sound(reference) == delay
        aligned = audio.align_to(reference, late)
        assert len(aligned) == len(reference)
        # the shift is found on a 5 ms grid, so the vocal is back within 5 ms of where it belongs
        assert abs(_first_sound(aligned) - _first_sound(reference)) <= 0.005 * audio.SR, delay_s
    early = audio.align_to(reference, reference[int(0.030 * audio.SR):])        # the vocal came back 30 ms early
    second_note = int(0.95 * audio.SR)                                           # the test tone's second note starts at 1.0 s
    assert abs(_first_sound(early[second_note:]) - _first_sound(reference[second_note:])) <= 0.005 * audio.SR
    # a vocal that is already in time is left exactly where it is
    assert np.array_equal(audio.align_to(reference, reference.copy()), reference)


def test_fit_length_trims_and_pads():
    x = np.arange(5, dtype=np.float32)
    assert audio.fit_length(x, 3).tolist() == [0, 1, 2]
    assert audio.fit_length(x, 7).tolist() == [0, 1, 2, 3, 4, 0, 0]
