"""Daily stats series."""
from __future__ import annotations

from datetime import datetime, timedelta

from studyforge_hub import db

IST = db.IST


def test_stats_daily_shape_and_default_range(client):
    r = client.get("/api/stats/daily")
    assert r.status_code == 200
    d = r.json()
    assert len(d) == 14
    assert all(set(x) == {"date", "tasks_done", "minutes_studied"} for x in d)


def test_stats_counts_done_tasks(client, raw_db):
    today = datetime.now(IST).date().isoformat()
    raw_db.execute(
        "INSERT INTO tasks(title, planned_start, planned_minutes, status, created_at, done_at)"
        " VALUES (?, ?, ?, 'done', ?, ?)",
        ("done task", f"{today}T09:00:00+05:30", 30, f"{today}T08:00:00+05:30",
         f"{today}T09:30:00+05:30"),
    )
    raw_db.commit()
    r = client.get(f"/api/stats/daily?from={today}&to={today}")
    assert r.status_code == 200
    assert r.json()[0]["tasks_done"] == 1


def test_stats_counts_minutes_studied(client, raw_db):
    today = datetime.now(IST).date().isoformat()
    now = datetime.now(IST)
    raw_db.execute(
        "INSERT INTO sessions(started_at, ended_at, device, status, last_heartbeat)"
        " VALUES (?, ?, ?, 'ended', ?)",
        ((now - timedelta(minutes=40)).isoformat(), now.isoformat(), "l2",
         now.isoformat()),
    )
    raw_db.commit()
    r = client.get(f"/api/stats/daily?from={today}&to={today}")
    assert r.json()[0]["minutes_studied"] == 40


def test_stats_rejects_bad_range(client):
    assert client.get("/api/stats/daily?from=2026-12-20&to=2026-12-10").status_code == 422
    assert client.get("/api/stats/daily?from=notadate").status_code == 422