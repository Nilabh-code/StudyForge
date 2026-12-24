"""StudyForge hub database layer: schema, time helpers, session reaping."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Union
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  subject TEXT,
  planned_start TEXT NOT NULL,
  planned_minutes INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL,
  done_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT NOT NULL,
  ended_at TEXT,
  device TEXT NOT NULL,
  task_id INTEGER REFERENCES tasks(id),
  status TEXT NOT NULL DEFAULT 'active',
  last_heartbeat TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,
  subject TEXT,
  content TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""


def now_ist() -> str:
    """Current time as an IST ISO-8601 string."""
    return datetime.now(IST).isoformat()


def connect(path: Union[str, Path]) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def _parse(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return dt.astimezone(IST)


def duration_minutes(started_at: str, ended_at: Union[str, None]) -> float:
    """Minutes between started_at and ended_at (or now). Never negative."""
    end = _parse(ended_at) if ended_at else datetime.now(IST)
    return max(0.0, (end - _parse(started_at)).total_seconds() / 60.0)


def reap_interrupted(conn: sqlite3.Connection, stale_seconds: int = 90) -> int:
    """Close active sessions whose heartbeat is older than stale_seconds.

    A reaped session keeps its last heartbeat as ended_at, so the time up to
    the crash is still counted; status becomes 'interrupted'.
    """
    cutoff = (datetime.now(IST) - timedelta(seconds=stale_seconds)).isoformat()
    cur = conn.execute(
        "UPDATE sessions SET status = 'interrupted', ended_at = last_heartbeat "
        "WHERE status = 'active' AND last_heartbeat < ?",
        (cutoff,),
    )
    conn.commit()
    return cur.rowcount