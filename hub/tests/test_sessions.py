"""Sessions API: lifecycle, duplicate guard, interrupt reaping, offline record."""
from __future__ import annotations

from datetime import datetime, timedelta

from studyforge_hub import db


def _planned() -> str:
    return (datetime.now(db.IST) + timedelta(hours=1)).isoformat()


def test_lifecycle_start_heartbeat_end(client, auth):
    r = client.post("/api/sessions/start", json={"device": "laptop2"}, headers=auth)
    assert r.status_code == 201
    sid = r.json()["id"]
    assert client.post(f"/api/sessions/{sid}/heartbeat", headers=auth).status_code == 200
    assert client.post(f"/api/sessions/{sid}/end", headers=auth).status_code == 200
    # ending twice -> 409
    assert client.post(f"/api/sessions/{sid}/end", headers=auth).status_code == 409


def test_duplicate_active_per_device_rejected(client, auth):
    client.post("/api/sessions/start", json={"device": "laptop2"}, headers=auth)
    r = client.post("/api/sessions/start", json={"device": "laptop2"}, headers=auth)
    assert r.status_code == 409


def test_two_devices_allowed(client, auth):
    r1 = client.post("/api/sessions/start", json={"device": "laptop2"}, headers=auth)
    r2 = client.post("/api/sessions/start", json={"device": "pc"}, headers=auth)
    assert r1.status_code == 201 and r2.status_code == 201


def test_unknown_task_rejected(client, auth):
    r = client.post(
        "/api/sessions/start", json={"device": "l2", "task_id": 99999}, headers=auth
    )
    assert r.status_code == 422


def test_heartbeat_unknown_session_404(client, auth):
    r = client.post("/api/sessions/99999/heartbeat", headers=auth)
    assert r.status_code == 404


def test_stale_session_reaped_as_interrupted(client, raw_db, auth):
    r = client.post("/api/sessions/start", json={"device": "laptop2"}, headers=auth)
    sid = r.json()["id"]
    old = (datetime.now(db.IST) - timedelta(minutes=5)).isoformat()
    raw_db.execute("UPDATE sessions SET last_heartbeat = ? WHERE id = ?", (old, sid))
    raw_db.commit()
    # any session-listing call triggers reaping
    rows = client.get("/api/sessions", headers=auth).json()["sessions"]
    s = next(s for s in rows if s["id"] == sid)
    assert s["status"] == "interrupted"
    assert s["ended_at"] == old


def test_record_offline_session_counted(client, auth):
    now = datetime.now(db.IST)
    # the widget attributes sessions by started_at's day, so the window must
    # sit inside "today" — right after midnight, now-30min would fall on the
    # previous day and not count toward today.
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    body = {
        "device": "laptop2",
        "started_at": day_start.isoformat(),
        "ended_at": (day_start + timedelta(minutes=30)).isoformat(),
    }
    r = client.post("/api/sessions/record", json=body, headers=auth)
    assert r.status_code == 201
    d = client.get("/api/widget").json()
    assert d["studied_minutes_today"] == 30


def test_record_rejects_bad_range(client, auth):
    now = datetime.now(db.IST)
    body = {
        "device": "laptop2",
        "started_at": now.isoformat(),
        "ended_at": (now - timedelta(minutes=5)).isoformat(),
    }
    r = client.post("/api/sessions/record", json=body, headers=auth)
    assert r.status_code == 422


def test_sessions_date_filter(client, auth):
    client.post("/api/sessions/start", json={"device": "laptop2"}, headers=auth)
    today = datetime.now(db.IST).date().isoformat()
    rows = client.get(f"/api/sessions?date={today}", headers=auth).json()["sessions"]
    assert len(rows) == 1
    other = (datetime.now(db.IST) + timedelta(days=1)).date().isoformat()
    rows2 = client.get(f"/api/sessions?date={other}", headers=auth).json()["sessions"]
    assert rows2 == []