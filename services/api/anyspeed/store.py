"""Run history: what was asked and what each engine answered (never the audio).

Two implementations behind one small interface:

* ``NullStore``    - nothing is kept server-side; the web app falls back to the
  browser's own history.
* ``UpstashStore`` - Redis over HTTPS (Upstash / Vercel Marketplace). Chosen
  because it needs no driver: plain REST calls with the standard library, so the
  API stays dependency-light. Enabled when the REST URL and token are present
  in the environment.
"""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request

log = logging.getLogger("anyspeed.store")

_CLIENT_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
RUNS_KEY = "anyspeed:runs"
TOTAL_KEY = "anyspeed:runs_total"
GLOBAL_KEEP = 2000
CLIENT_KEEP = 300
CLIENT_TTL_S = 180 * 24 * 3600


def clean_client_id(value: str | None) -> str | None:
    return value if value and _CLIENT_ID.match(value) else None


class NullStore:
    persistent = False

    def add(self, summary: dict, client_id: str | None) -> None:
        return None

    def recent(self, client_id: str | None, limit: int) -> list[dict]:
        return []

    def total(self) -> int | None:
        return None


class UpstashStore:
    persistent = True

    def __init__(self, url: str, token: str, timeout: float = 2.5):
        self.url = url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _pipeline(self, commands: list[list]) -> list:
        req = urllib.request.Request(
            self.url + "/pipeline",
            data=json.dumps(commands).encode(),
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())

    def add(self, summary: dict, client_id: str | None) -> None:
        payload = json.dumps(summary, separators=(",", ":"))
        cmds = [["LPUSH", RUNS_KEY, payload], ["LTRIM", RUNS_KEY, 0, GLOBAL_KEEP - 1], ["INCR", TOTAL_KEY]]
        if client_id:
            key = f"anyspeed:client:{client_id}"
            cmds += [["LPUSH", key, payload], ["LTRIM", key, 0, CLIENT_KEEP - 1], ["EXPIRE", key, CLIENT_TTL_S]]
        try:
            self._pipeline(cmds)
        except (urllib.error.URLError, OSError, ValueError) as exc:   # history must never break recognition
            log.warning("history write failed: %s", exc)

    def recent(self, client_id: str | None, limit: int) -> list[dict]:
        key = f"anyspeed:client:{client_id}" if client_id else RUNS_KEY
        try:
            res = self._pipeline([["LRANGE", key, 0, max(0, limit - 1)]])
            rows = res[0].get("result") or []
            return [json.loads(r) for r in rows]
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, AttributeError) as exc:
            log.warning("history read failed: %s", exc)
            return []

    def total(self) -> int | None:
        try:
            res = self._pipeline([["GET", TOTAL_KEY]])
            value = res[0].get("result")
            return int(value) if value is not None else 0
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, AttributeError, TypeError):
            return None


def store_from_env(env=os.environ):
    url = env.get("KV_REST_API_URL") or env.get("UPSTASH_REDIS_REST_URL")
    token = env.get("KV_REST_API_TOKEN") or env.get("UPSTASH_REDIS_REST_TOKEN")
    if url and token:
        return UpstashStore(url, token)
    return NullStore()
