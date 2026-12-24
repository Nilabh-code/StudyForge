"""Widget endpoint: shape, today's minutes, next-task math."""
from __future__ import annotations

from datetime import datetime, timedelta

from studyforge_hub import db

IST = db.IST


def test_widget_shape(client):
    r = client.get("/api/widget")
    assert r.status_code == 200
    d = r.json()
    assert set(d) == {
        "studied_minutes_today",
        "planned_minutes_today",
        "tasks_today",
        "active_session",
        "next_task",
        "server_time",
    }
    assert d["studied_minutes_today"] == 0
    assert d["planned_minutes_today"] == 0
    assert d["tasks_today"] == []
    assert d["next_task"] is None
    assert d["active_session"] is None


def test_widget_cors_allows_cross_origin_reads(client):
    r = client.get("/api/widget")
    assert r.headers.get("access-control-allow-origin") == "*"
    # token routes must NOT gain the public CORS grant
    r2 = client.get("/api/tasks")
    assert r2.headers.get("access-control-allow-origin") is None


def test_widget_popup_data(client, auth, raw_db):
    """planned minutes, today's task list and active-session detail."""
    now = datetime.now(IST)
    # fixed intra-day times so the test never straddles midnight
    client.post(
        "/api/tasks",
        json={"title": "Physics mock", "subject": "Physics",
              "planned_start": now.replace(hour=22, minute=0).isoformat(),
              "planned_minutes": 50},
        headers=auth,
    )
    client.post(
        "/api/tasks",
        json={"title": "Hindi ch. 4", "subject": "Hindi",
              "planned_start": now.replace(hour=6, minute=0).isoformat(),
              "planned_minutes": 30},
        headers=auth,
    )
    # a task planned yesterday must not leak into today's list
    client.post(
        "/api/tasks",
        json={"title": "yesterday", "planned_start": (now - timedelta(days=1)).isoformat(),
              "planned_minutes": 99},
        headers=auth,
    )
    client.post("/api/sessions/start", json={"device": "l2"}, headers=auth)
    d = client.get("/api/widget").json()
    assert d["planned_minutes_today"] == 80
    titles = [t["title"] for t in d["tasks_today"]]
    assert titles == ["Hindi ch. 4", "Physics mock"]  # sorted by planned_start
    assert d["tasks_today"][0]["subject"] == "Hindi"
    a = d["active_session"]
    assert a is not None
    assert a["device"] == "l2"
    assert a["task_title"] is None  # session started without a task


def test_widget_active_session_flag(client, auth):
    client.post("/api/sessions/start", json={"device": "l2"}, headers=auth)
    d = client.get("/api/widget").json()
    assert d["active_session"] is not None
    assert d["active_session"]["device"] == "l2"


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