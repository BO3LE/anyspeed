"""The defaults spend nothing, and the key has exactly one home."""
from __future__ import annotations

import pytest

from studio.config import STUDIO_DIR, Secret, Settings, is_elevenlabs_url, is_loopback_url


def test_defaults_cannot_spend_anything():
    settings = Settings.load(environ={}, env_file=None)
    assert settings.live is False
    assert settings.presentation is False
    assert settings.elevenlabs_base_url == ""
    assert not settings.elevenlabs_api_key
    assert settings.port == 8100
    assert 0 < settings.live_reserve < settings.month_cap


def test_live_needs_exactly_1():
    for value in ("true", "yes", "on", "0", " ", "2"):
        assert Settings.load(environ={"STUDIO_ELEVENLABS_LIVE": value}, env_file=None).live is False
    assert Settings.load(environ={"STUDIO_ELEVENLABS_LIVE": "1"}, env_file=None).live is True


def test_key_is_read_from_the_env_file_only(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\nELEVENLABS_API_KEY='from-the-file'\nSTUDIO_MONTH_CAP=500\nSTUDIO_LIVE_RESERVE=100\n")
    from_shell = Settings.load(environ={"ELEVENLABS_API_KEY": "from-the-shell"}, env_file=None)
    assert not from_shell.elevenlabs_api_key                       # a key exported in the shell is ignored
    both = Settings.load(environ={"ELEVENLABS_API_KEY": "from-the-shell", "STUDIO_MONTH_CAP": "900"}, env_file=env_file)
    assert both.elevenlabs_api_key.reveal() == "from-the-file"
    assert both.month_cap == 900 and both.live_reserve == 100      # for everything else the environment wins over the file


def test_a_secret_never_prints():
    secret = Secret("do-not-print-me")
    settings = Settings(elevenlabs_api_key=secret)
    for text in (repr(secret), str(secret), f"{secret}", repr(settings)):
        assert "do-not-print-me" not in text


def test_bad_budget_values_stop_the_service():
    with pytest.raises(ValueError):
        Settings.load(environ={"STUDIO_MONTH_CAP": "100", "STUDIO_LIVE_RESERVE": "200"}, env_file=None)
    with pytest.raises(ValueError):
        Settings.load(environ={"STUDIO_MONTH_CAP": "lots"}, env_file=None)
    with pytest.raises(ValueError):
        Settings.load(environ={"STUDIO_MONTH_CAP": "-5"}, env_file=None)


def test_which_urls_count_as_this_machine_and_as_elevenlabs():
    for url in ("http://127.0.0.1:9001", "http://localhost:1", "http://[::1]:8000", "https://127.0.0.1"):
        assert is_loopback_url(url), url
    for url in ("http://127.0.0.1.example.com", "http://localhost.example.com", "https://api.elevenlabs.io", "ftp://127.0.0.1", ""):
        assert not is_loopback_url(url), url
    for url in ("https://api.elevenlabs.io", "https://api.eu.residency.elevenlabs.io"):
        assert is_elevenlabs_url(url), url
    for url in ("http://api.elevenlabs.io", "https://elevenlabs.io.example.com", "https://notelevenlabs.io", "https://example.com"):
        assert not is_elevenlabs_url(url), url


def test_the_env_file_and_local_data_are_git_ignored():
    ignored = (STUDIO_DIR / ".gitignore").read_text().split()
    assert ".env" in ignored and "var/" in ignored and ".venv/" in ignored
    example = (STUDIO_DIR / ".env.example").read_text()
    assert "STUDIO_ELEVENLABS_LIVE=0" in example
    key_lines = [line for line in example.splitlines() if line.strip().startswith("ELEVENLABS_API_KEY")]
    assert key_lines == ["ELEVENLABS_API_KEY="]                    # the example holds no key
