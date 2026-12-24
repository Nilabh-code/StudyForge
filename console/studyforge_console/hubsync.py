"""Outbox: offline-resilient event spool for the StudyForge console.

Events are stored oldest-first in SQLite and drained in order; an event is
removed only after its send succeeds, so a hub outage never loses or
reorders events.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Callable
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

SCHEMA = """
CREATE TABLE IF NOT EXISTS outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_type TEXT NOT NULL,
  payload TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(IST).isoformat()


class Outbox:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def add(self, event_type: str, payload: dict) -> None:
        self.conn.execute(
            "INSERT INTO outbox(event_type, payload, created_at) VALUES (?, ?, ?)",
            (event_type, json.dumps(payload), _now()),
        )
        self.conn.commit()

    def pending(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]

    def drain(self, send: Callable[[str, dict], bool]) -> int:
        """Send oldest events first; stop at the first failure. Returns count sent."""
        sent = 0
        rows = self.conn.execute(
            "SELECT id, event_type, payload FROM outbox ORDER BY id"
        ).fetchall()
        for rid, etype, payload in rows:
            if send(etype, json.loads(payload)):
                self.conn.execute("DELETE FROM outbox WHERE id = ?", (rid,))
                self.conn.commit()
                sent += 1
            else:
                break
        return sent

    def close(self) -> None:
        self.conn.close()