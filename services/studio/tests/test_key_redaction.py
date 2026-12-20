"""The API key, read from a ``.env`` file, never shows up anywhere but the ``xi-api-key`` header:
not in the settings' printed form, the scripts' output, the logs, the HTTP answers, an error
message or any file the Studio writes."""
from __future__ import annotations

import dataclasses
import io
import logging

import httpx
import soundfile as sf

from studio import account, audio, trial, voice_design
from studio.app import create_app
from studio.config import Settings
from studio.providers.elevenlabs import classify_error
from studio.sources import SourceResolver

from .serving import Served

SENTINEL = "sk_redaction_sentinel_0123456789abcdef"     # not a real key: the fake server is told to accept it


def _all_files(*roots):
    for root in roots:
        for path in root.rglob("*"):
            if path.is_file():
                yield path


def test_the_key_never_leaves_the_header(tmp_path, settings, fake, sample, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    env = tmp_path / "studio.env"
    env.write_text(f"STUDIO_ELEVENLABS_LIVE=0\nELEVENLABS_API_KEY={SENTINEL}\n", encoding="utf-8")
    loaded = Settings.load(environ={}, env_file=env)
    assert loaded.elevenlabs_api_key.reveal() == SENTINEL
    assert SENTINEL not in repr(loaded) and SENTINEL not in str(loaded.elevenlabs_api_key)
    assert Settings.load(environ={"ELEVENLABS_API_KEY": "from-the-shell"}, env_file=tmp_path / "none.env").elevenlabs_api_key.reveal() == ""

    fake.api_key = SENTINEL
    s = dataclasses.replace(settings, live=True, elevenlabs_base_url=fake.url, elevenlabs_api_key=loaded.elevenlabs_api_key)
    voice_json = settings.personas_dir / "rashed" / "voice.json"
    voice_json.write_text(voice_json.read_text(encoding="utf-8").replace('"voice-rashed-test"', "null"), encoding="utf-8")
    printed = io.StringIO()

    account.main([], settings=s)
    assert voice_design.main(["design", "--yes"], settings=s, stdout=printed, ask=None) == 0
    assert voice_design.main(["save", "--preview", "1", "--yes"], settings=s, stdout=printed, ask=None) == 0
    clip = io.BytesIO()
    sf.write(clip, sample[: 2 * audio.SR], audio.SR, format="WAV", subtype="PCM_16")
    upload = SourceResolver(s).uploads.add(clip.getvalue(), license_text="Our own recording", filename="take.wav")["upload_id"]
    assert trial.main(["--upload-id", upload, "--yes"], settings=s, stdout=printed, ask=None) == 0

    answers = []
    with Served(create_app(s)) as served, httpx.Client(base_url=served.url, timeout=30, trust_env=False) as client:
        for path in ("/health", "/v1/credits", "/v1/personas"):
            answers.append(client.get(path).text)
        answers.append(client.post("/v1/estimate", json={"persona_id": "rashed", "provider": "elevenlabs", "duration_s": 5}).text)
        fake.fail = "plan"
        job = client.post("/v1/performances", json={"persona_id": "rashed", "source": {"kind": "sample"}, "provider": "elevenlabs",
                                                    "allow_live": True, "duration_s": 2.0, "seed": 9})
        answers.append(job.text)
        answers.append(client.get(f"/v1/performances/{job.json()['id']}").text)

    # an error body that echoes the key back is not repeated in the Studio's message
    echoed = classify_error(401, f'{{"detail": {{"status": "invalid_api_key", "message": "bad key {SENTINEL}"}}}}')
    out, err = capsys.readouterr()
    seen = [printed.getvalue(), out, err, caplog.text, str(echoed), *answers]
    assert all(SENTINEL not in text for text in seen)
    assert SENTINEL in fake.seen_keys                                     # it was sent, as the header, and only there
    for path in _all_files(s.data_dir, s.personas_dir):
        assert SENTINEL.encode() not in path.read_bytes(), f"the key is in {path}"
