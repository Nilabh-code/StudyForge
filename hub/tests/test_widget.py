"""Widget endpoint: shape, today's minutes, next-task math."""
from __future__ import annotations

from datetime import datetime, timedelta

from studyforge_hub import db

IST = db.IST


def test_widget_shape(client):
    r = client.get("/api/widget")
    assert r.status_code == 200
    d = r.json()
    assert set(d) == {"studied_minutes_today", "next_task", "active_session"}
    assert d["studied_minutes_today"] == 0
    assert d["next_task"] is None
    assert d["active_session"] is False


def test_widget_active_session_flag(client, auth):
    client.post("/api/sessions/start", json={"device": "l2"}, headers=auth)
    d = client.get("/api/widget").json()
    assert d["active_session"] is True


def test_widget_minutes_from_yesterday_excluded(client, raw_db):
    start_dt = (datetime.now(IST) - timedelta(days=1)).replace(
        hour=23, minute=50, second=0, microsecond=0
    )
    end_dt = start_dt + timedelta(minutes=20)  # crosses midnight
    raw_db.execute(
        "INSERT INTO sessions(started_at, ended_at, device, status, last_heartbeat)"
        " VALUES (?, ?, ?, 'ended', ?)",
        (start_dt.isoformat(), end_dt.isoformat(), "l2", end_dt.isoformat()),
    )
    raw_db.commit()
    d = client.get("/api/widget").json()
    assert d["studied_minutes_today"] == 0


def test_widget_counts_today_ended_session(client, raw_db):
    now = datetime.now(IST)
    start = (now - timedelta(minutes=25)).isoformat()
    raw_db.execute(
        "INSERT INTO sessions(started_at, ended_at, device, status, last_heartbeat)"
        " VALUES (?, ?, ?, 'ended', ?)",
        (start, now.isoformat(), "l2", now.isoformat()),
    )
    raw_db.commit()
    d = client.get("/api/widget").json()
    assert d["studied_minutes_today"] == 25


def test_widget_next_task_counts_down(client, auth):
    start = (datetime.now(IST) + timedelta(minutes=90)).isoformat()
    client.post(
        "/api/tasks",
        json={"title": "Maths mocks", "planned_start": start, "planned_minutes": 60},
        headers=auth,
    )
    d = client.get("/api/widget").json()
    nt = d["next_task"]
    assert nt["title"] == "Maths mocks"
    assert nt["planned_minutes"] == 60
    assert 88 <= nt["starts_in_minutes"] <= 90


def test_widget_never_picks_past_task(client, auth):
    past = (datetime.now(IST) - timedelta(hours=2)).isoformat()
    client.post(
        "/api/tasks",
        json={"title": "already over", "planned_start": past, "planned_minutes": 30},
        headers=auth,
    )
    d = client.get("/api/widget").json()
    assert d["next_task"] is None


def test_widget_starts_in_minutes_not_negative(client, auth, raw_db):
    # task planned 10 seconds from now -> ceil could round to 1, never negative
    start = (datetime.now(IST) + timedelta(seconds=10)).isoformat()
    client.post(
        "/api/tasks",
        json={"title": "soon", "planned_start": start, "planned_minutes": 5},
        headers=auth,
    )
    d = client.get("/api/widget").json()
    assert d["next_task"]["starts_in_minutes"] >= 0