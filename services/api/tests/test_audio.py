import struct

import numpy as np
import pytest

from anyspeed.audio import AudioError, decode_wav, encode_wav_pcm16, resample, rms_db


def tone(freq, sr, seconds=1.0):
    return np.sin(2 * np.pi * freq * np.arange(int(sr * seconds)) / sr).astype(np.float32) * 0.5


def test_wav_roundtrip_pcm16():
    x = tone(440, 8000)
    y, sr = decode_wav(encode_wav_pcm16(x, 8000))
    assert sr == 8000 and len(y) == len(x)
    assert np.max(np.abs(x - y)) < 1.0 / 32768 + 1e-6


def test_decode_stereo_float32_with_extra_chunk():
    sr, x = 44100, tone(1000, 44100, 0.25)
    stereo = np.stack([x, -x * 0.5], axis=1).astype("<f4").tobytes()
    fmt = struct.pack("<HHIIHH", 3, 2, sr, sr * 8, 8, 32)
    junk = b"LIST" + struct.pack("<I", 5) + b"abcde" + b"\x00"       # odd-sized chunk, word aligned
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + junk + b"data" + struct.pack("<I", len(stereo)) + stereo
    y, got = decode_wav(b"RIFF" + struct.pack("<I", len(body)) + body)
    assert got == sr and len(y) == len(x)
    assert np.allclose(y, x * 0.25, atol=1e-6)                        # mono = mean of the two channels


@pytest.mark.parametrize("payload", [b"", b"not audio at all", b"RIFF\x00\x00\x00\x00WAVE"])
def test_decode_rejects_garbage(payload):
    with pytest.raises(AudioError):
        decode_wav(payload)


@pytest.mark.parametrize("sr_in", [44100, 48000, 16000, 22050, 11025])
def test_resample_keeps_frequency_and_level(sr_in):
    y = resample(tone(1000, sr_in), sr_in, 8000)
    assert abs(len(y) - 8000) <= 1
    spec = np.abs(np.fft.rfft(y[1000:7000] * np.hanning(6000)))
    assert abs(np.argmax(spec) * 8000 / 6000 - 1000) < 3
    assert abs(float(np.sqrt(np.mean(y[1000:7000] ** 2))) - 0.5 / np.sqrt(2)) < 0.01


def test_resample_removes_content_above_new_nyquist():
    y = resample(tone(6000, 44100), 44100, 8000)        # 6 kHz cannot exist at 8 kHz sampling
    assert rms_db(y[500:-500]) < -45


def test_rms_db_of_silence_and_full_scale():
    assert rms_db(np.zeros(100, np.float32)) == -120.0
    assert abs(rms_db(np.ones(100, np.float32))) < 1e-6
