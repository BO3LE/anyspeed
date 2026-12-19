"""The credit ledger: every call that can cost credits is written here before it is made.

Contract, section 6. The ledger is one of three independent stops (with the key's own credit limit
on ElevenLabs' side and the off-by-default switch). It holds a monthly cap and, inside the cap, a
live reserve for the presentation:

- an ordinary call may not take the month's spending above ``month_cap - live_reserve``, and may
  not leave the account with less than ``live_reserve``;
- with presentation mode on (``STUDIO_PRESENTATION=1``) a call may use the reserve, up to the cap;
- no call may cost more than the account has left.

The true cost of a call is the account's balance after it minus the balance before it. A call
whose balance could not be read afterwards counts at its estimate until someone corrects it.

"The month" is the account's own billing period: each row stores the period's reset time, as read
from the account just before the call, and a row counts for as long as that time is in the future.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

_SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at        TEXT    NOT NULL,
    created_unix      REAL    NOT NULL,
    account           TEXT    NOT NULL,
    provider          TEXT    NOT NULL,
    purpose           TEXT    NOT NULL,
    cache_key         TEXT,
    persona_id        TEXT,
    seconds           REAL,
    credits_estimated INTEGER NOT NULL,
    credits_charged   INTEGER,
    balance_before    INTEGER,
    balance_after     INTEGER,
    period_end_unix   INTEGER,
    presentation      INTEGER NOT NULL DEFAULT 0,
    status            TEXT    NOT NULL,
    error             TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    kind        TEXT NOT NULL,
    detail      TEXT NOT NULL
);
"""


class BudgetExceeded(Exception):
    """The ledger refuses the call. Nothing was sent."""


def _now_iso(now: float) -> str:
    return datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Ledger:
    def __init__(self, path: Path, *, month_cap: int, live_reserve: int, presentation: bool = False,
                 clock: Callable[[], float] = time.time):
        if month_cap < 0 or live_reserve < 0 or live_reserve > month_cap:
            raise ValueError("need 0 <= live_reserve <= month_cap")
        self.path = Path(path)
        self.month_cap = int(month_cap)
        self.live_reserve = int(live_reserve)
        self.presentation = bool(presentation)
        self._clock = clock
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(str(self.path), timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    # ------------------------------------------------------------------ reading

    def _month_spent(self, db: sqlite3.Connection, account: str, now: float) -> int:
        row = db.execute(
            "SELECT COALESCE(SUM(COALESCE(credits_charged, credits_estimated)), 0) AS spent FROM calls "
            "WHERE account = ? AND (period_end_unix IS NULL OR period_end_unix > ?)", (account, now)).fetchone()
        return int(row["spent"])

    def month_spent(self, account: str) -> int:
        """Credits this account has spent through the Studio in the billing period that is still running."""
        with self._lock, self._connect() as db:
            return self._month_spent(db, account, self._clock())

    def ceiling(self) -> int:
        """How far the month's spending may go right now."""
        return self.month_cap if self.presentation else self.month_cap - self.live_reserve

    def refusal(self, account: str, estimate: int, *, used: int, limit: int) -> str | None:
        """Why a call estimated at ``estimate`` credits would be refused, or None if it would be allowed."""
        with self._lock, self._connect() as db:
            return self._refusal(db, account, estimate, used=used, limit=limit, now=self._clock())

    def _refusal(self, db: sqlite3.Connection, account: str, estimate: int, *, used: int, limit: int, now: float) -> str | None:
        remaining = int(limit) - int(used)
        spent = self._month_spent(db, account, now)
        if estimate > remaining:
            return f"the account has {remaining} credits left and this conversion is estimated at {estimate}"
        if spent + estimate > self.month_cap:
            return f"the monthly cap is {self.month_cap} credits; {spent} are spent and this conversion is estimated at {estimate}"
        if not self.presentation:
            if spent + estimate > self.month_cap - self.live_reserve:
                return (f"{self.live_reserve} of the {self.month_cap}-credit cap are reserved for the presentation; "
                        f"{spent} are spent and this conversion is estimated at {estimate}")
            if remaining - estimate < self.live_reserve:
                return (f"the account has {remaining} credits left and {self.live_reserve} are reserved for the presentation; "
                        f"this conversion is estimated at {estimate}")
        return None

    def calls(self, account: str | None = None) -> list[dict]:
        with self._lock, self._connect() as db:
            if account is None:
                rows = db.execute("SELECT * FROM calls ORDER BY id").fetchall()
            else:
                rows = db.execute("SELECT * FROM calls WHERE account = ? ORDER BY id", (account,)).fetchall()
        return [dict(r) for r in rows]

    def total_charged(self, account: str) -> int:
        """The sum of the measured charges (rows whose balance difference was read)."""
        with self._lock, self._connect() as db:
            row = db.execute("SELECT COALESCE(SUM(credits_charged), 0) AS total FROM calls WHERE account = ?", (account,)).fetchone()
        return int(row["total"])

    def events(self, kind: str | None = None) -> list[dict]:
        with self._lock, self._connect() as db:
            if kind is None:
                rows = db.execute("SELECT * FROM events ORDER BY id").fetchall()
            else:
                rows = db.execute("SELECT * FROM events WHERE kind = ? ORDER BY id", (kind,)).fetchall()
        return [{"id": r["id"], "created_at": r["created_at"], "kind": r["kind"], "detail": json.loads(r["detail"])} for r in rows]

    # ------------------------------------------------------------------ writing

    def reserve(self, account: str, *, estimate: int, used: int, limit: int, provider: str = "elevenlabs",
                purpose: str = "voice-changer", cache_key: str | None = None, persona_id: str | None = None,
                seconds: float | None = None, period_end_unix: int | None = None) -> int:
        """Check the budget and, if the call is allowed, write it down as started. One atomic step.

        Raises BudgetExceeded when the call may not be made. The row counts at its estimate from
        this moment, so a crash in the middle of a call can only make the ledger stricter.
        """
        now = self._clock()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                reason = self._refusal(db, account, estimate, used=used, limit=limit, now=now)
                if reason is not None:
                    db.execute("ROLLBACK")
                    raise BudgetExceeded(reason)
                cursor = db.execute(
                    "INSERT INTO calls (created_at, created_unix, account, provider, purpose, cache_key, persona_id, seconds, "
                    "credits_estimated, balance_before, period_end_unix, presentation, status) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'started')",
                    (_now_iso(now), now, account, provider, purpose, cache_key, persona_id, seconds, int(estimate), int(used),
                     period_end_unix, 1 if self.presentation else 0))
                db.execute("COMMIT")
                return int(cursor.lastrowid)
            except BudgetExceeded:
                raise
            except Exception:
                db.execute("ROLLBACK")
                raise

    def close_call(self, call_id: int, *, status: str, credits_charged: int | None, balance_after: int | None,
                   error: str | None = None) -> None:
        """Record how a started call ended and what it really cost (None if the balance could not be read)."""
        if status not in ("ok", "failed"):
            raise ValueError("status is 'ok' or 'failed'")
        with self._lock, self._connect() as db:
            db.execute("UPDATE calls SET status = ?, credits_charged = ?, balance_after = ?, error = ? WHERE id = ?",
                       (status, credits_charged, balance_after, error, call_id))

    def event(self, kind: str, **detail: Any) -> None:
        """Note something that did not cost anything: a refusal, a fall-through, a cache hit."""
        with self._lock, self._connect() as db:
            db.execute("INSERT INTO events (created_at, kind, detail) VALUES (?, ?, ?)",
                       (_now_iso(self._clock()), kind, json.dumps(detail, sort_keys=True, default=str)))
