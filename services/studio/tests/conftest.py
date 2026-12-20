"""Shared fixtures. No test needs the network, another phase, or ElevenLabs.

A guard makes that a fact rather than a habit: while the tests run, any attempt to resolve or
connect to a host other than this machine is recorded and fails the test that made it.
"""
from __future__ import annotations

import dataclasses
import importlib.abc
import json
import os
import shutil
import socket
import sys
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")

import pytest  # noqa: E402

from studio import audio  # noqa: E402
from studio import config as _config  # noqa: E402
from studio.config import Secret, Settings  # noqa: E402
from studio.providers import ElevenLabsClient, ElevenLabsProvider, build_providers  # noqa: E402
from studio.sources import synthesize_sample  # noqa: E402

from .fake_elevenlabs import FAKE_KEY, FakeAccount, build_fake  # noqa: E402
from .serving import Served  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
REPO_PERSONAS = REPO / "personas"
REPO_TRACKS = REPO / "services" / "api" / "data" / "tracks.json"

# ---------------------------------------------------------------- the developer's .env is not read

_real_read_env_file = _config.read_env_file


def _read_env_file_but_not_the_real_one(path):
    """``services/studio/.env`` may hold a real key and real settings. No test reads it: code that would
    load it during a test gets an empty file instead. A test that wants a ``.env`` writes its own."""
    try:
        if Path(path).resolve() == _config.ENV_FILE.resolve():
            return {}
    except OSError:
        return {}
    return _real_read_env_file(path)


_config.read_env_file = _read_env_file_but_not_the_real_one

# ---------------------------------------------------------------- nothing leaves this machine

BLOCKED: list[str] = []
_LOCAL = {"127.0.0.1", "localhost", "::1", "0.0.0.0", ""}
_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_real_getaddrinfo = socket.getaddrinfo


def _host_of(address) -> str | None:
    return str(address[0]) if isinstance(address, tuple) and address else None      # a unix-socket path is local by nature


def _guarded_connect(self, address):
    host = _host_of(address)
    if host is not None and host not in _LOCAL:
        BLOCKED.append(f"connect {host}")
        raise OSError(f"tests may not connect to {host}")
    return _real_connect(self, address)


def _guarded_connect_ex(self, address):
    host = _host_of(address)
    if host is not None and host not in _LOCAL:
        BLOCKED.append(f"connect {host}")
        raise OSError(f"tests may not connect to {host}")
    return _real_connect_ex(self, address)


def _guarded_getaddrinfo(host, *args, **kwargs):
    name = host.decode() if isinstance(host, bytes) else host
    if name is not None and str(name) not in _LOCAL:
        BLOCKED.append(f"resolve {name}")
        raise socket.gaierror(f"tests may not resolve {name}")
    return _real_getaddrinfo(host, *args, **kwargs)


@pytest.fixture(autouse=True, scope="session")
def _network_guard():
    socket.socket.connect = _guarded_connect
    socket.socket.connect_ex = _guarded_connect_ex
    socket.getaddrinfo = _guarded_getaddrinfo
    yield
    socket.socket.connect = _real_connect
    socket.socket.connect_ex = _real_connect_ex
    socket.getaddrinfo = _real_getaddrinfo


@pytest.fixture(autouse=True)
def blocked():
    """The attempts to leave this machine made during one test. Any attempt fails the test."""
    BLOCKED.clear()
    yield BLOCKED
    assert BLOCKED == [], f"a test tried to leave this machine: {BLOCKED}"


# ---------------------------------------------------------------- the optional packages

OPTIONAL_STAGES = ("maqam", "visemes")


class _HideOptionalStages(importlib.abc.MetaPathFinder):
    """Makes ``import maqam`` and ``import visemes`` fail as on a machine where they are not installed."""

    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in OPTIONAL_STAGES:
            raise ModuleNotFoundError(f"No module named {fullname!r} (hidden by the test suite)", name=fullname)
        return None


@pytest.fixture(autouse=True)
def stand_in_stages(request):
    """The Studio as shipped, without the optional packages, whatever is installed next to it.

    The maqam engine (Phase 5) and the viseme analyser (Phase 4) are picked up when they can be
    imported. So that the suite says the same thing on every machine, they are hidden here and the
    stand-ins are used. A test marked ``real_stages`` gets the real packages (tests/test_real_stages.py).
    A test may still put a module of its own into ``sys.modules``: that is found before this finder is asked.
    """
    if request.node.get_closest_marker("real_stages"):
        yield
        return
    mine = lambda name: name.split(".")[0] in OPTIONAL_STAGES                      # noqa: E731
    saved = {name: module for name, module in sys.modules.items() if mine(name)}
    for name in saved:
        del sys.modules[name]
    finder = _HideOptionalStages()
    sys.meta_path.insert(0, finder)
    try:
        yield
    finally:
        sys.meta_path.remove(finder)
        for name in [name for name in sys.modules if mine(name)]:
            del sys.modules[name]
        sys.modules.update(saved)


# ---------------------------------------------------------------- the fake ElevenLabs

@pytest.fixture(scope="session")
def _fake_server():
    account = FakeAccount()
    with Served(build_fake(account)) as served:
        yield account, served.url


@pytest.fixture
def fake(_fake_server):
    """The fake account, reset for this test. ``fake.url`` is where it listens (127.0.0.1)."""
    account, url = _fake_server
    account.reset()
    account.url = url
    return account


# ---------------------------------------------------------------- personas, settings, audio

VOICE_IDS = {"rashed": "voice-rashed-test", "nova": "voice-nova-test"}      # layan and zayn stay undesigned


@pytest.fixture
def personas_dir(tmp_path) -> Path:
    """A copy of the repository's personas in which two of them have a (fake) designed voice."""
    root = tmp_path / "personas"
    shutil.copytree(REPO_PERSONAS, root)
    for persona_id, voice_id in VOICE_IDS.items():
        path = root / persona_id / "voice.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["providers"]["elevenlabs"]["voice_id"] = voice_id
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return root


@pytest.fixture
def settings(tmp_path, personas_dir) -> Settings:
    """Defaults, pointed at temporary folders: live conversion off, no base URL, no key."""
    return dataclasses.replace(Settings(), data_dir=tmp_path / "var", personas_dir=personas_dir, tracks_json=REPO_TRACKS,
                               library_audio_dir=tmp_path / "library", inline_jobs=True,
                               # never the real separation environment: a default test run starts no PyTorch
                               separation_python=tmp_path / "no-separation-env" / "bin" / "python", models_dir=tmp_path / "models")


def live(settings: Settings, fake, **changes) -> Settings:
    """The same settings with live conversion switched on against the fake server."""
    return dataclasses.replace(settings, live=True, elevenlabs_base_url=fake.url, elevenlabs_api_key=Secret(FAKE_KEY),
                               elevenlabs_timeout_s=changes.pop("timeout", 20.0), **changes)


def as_real(settings: Settings, personas, ledger) -> dict:
    """Providers in which the fake server stands for ElevenLabs itself, so `live` and `cached` can be tested.

    Built from the environment, a server on this machine is always treated as a test server and its
    results are labelled `mock`; only a test can ask for this.
    """
    providers = build_providers(settings, personas, ledger)
    client = ElevenLabsClient(settings.elevenlabs_base_url, settings.elevenlabs_api_key, live=settings.live,
                              timeout_s=settings.elevenlabs_timeout_s)
    providers["elevenlabs"] = ElevenLabsProvider(client=client, personas=personas, ledger=ledger, work_dir=settings.work_dir,
                                                 live=settings.live, credits_per_minute=settings.credits_per_minute,
                                                 has_key=bool(settings.elevenlabs_api_key), simulated=False)
    return providers


@pytest.fixture(scope="session")
def sample():
    return synthesize_sample()


@pytest.fixture
def vocal_path(tmp_path, sample) -> str:
    """Two seconds of the built-in test tone as a WAV file."""
    path = tmp_path / "vocal.wav"
    audio.write_wav(path, sample[: 2 * audio.SR])
    return str(path)
