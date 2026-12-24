"""Tasks API: create, list-by-date, status transitions, validation."""
from __future__ import annotations

from datetime import datetime, timedelta

from studyforge_hub import db

IST = db.IST


def _planned(minutes_ahead: int = 60) -> str:
    now = datetime.now(IST)
    target = now + timedelta(minutes=minutes_ahead)
    # The date-filter tests query ?date=today, and the endpoint matches on
    # substr(planned_start, 1, 10). Near midnight a plain +60min would roll
    # into tomorrow and the task would never match "today" — clamp instead.
    if target.date() > now.date():
        target = now.replace(hour=23, minute=59, second=0, microsecond=0)
    return target.isoformat()


def test_create_and_list_roundtrip(client, auth):
    r = client.post(
        "/api/tasks",
        json={
            "title": "Physics: rotational motion",
            "subject": "physics",
            "planned_start": _planned(),
            "planned_minutes": 45,
        },
        headers=auth,
    )
    assert r.status_code == 201
    tid = r.json()["id"]
    today = datetime.now(IST).date().isoformat()
    r2 = client.get(f"/api/tasks?date={today}", headers=auth)
    assert r2.status_code == 200
    tasks = r2.json()["tasks"]
    assert any(
        t["id"] == tid and t["title"] == "Physics: rotational motion" for t in tasks
    )


def test_date_filter_excludes_other_days(client, auth):
    other = (datetime.now(IST) + timedelta(days=2)).date().isoformat()
    r = client.get(f"/api/tasks?date={other}", headers=auth)
    assert r.status_code == 200
    assert r.json()["tasks"] == []


def test_patch_done_sets_done_at(client, auth):
    r = client.post(
        "/api/tasks",
        json={"title": "x", "planned_start": _planned(), "planned_minutes": 10},
        headers=auth,
    )
    tid = r.json()["id"]
    r2 = client.patch(f"/api/tasks/{tid}", json={"status": "done"}, headers=auth)
    assert r2.status_code == 200
    today = datetime.now(IST).date().isoformat()
    tasks = client.get(f"/api/tasks?date={today}", headers=auth).json()["tasks"]
    t = next(t for t in tasks if t["id"] == tid)
    assert t["status"] == "done"
    assert t["done_at"] is not None


def test_patch_unknown_task_404(client, auth):
    r = client.patch("/api/tasks/99999", json={"status": "done"}, headers=auth)
    assert r.status_code == 404


def test_invalid_inputs_rejected(client, auth):
    bad = [
        {"title": "", "planned_start": _planned(), "planned_minutes": 10},
        {"title": "x", "planned_start": "not-a-date", "planned_minutes": 10},
        {"title": "x", "planned_start": _planned(), "planned_minutes": 0},
        {"title": "x", "planned_start": _planned(), "planned_minutes": -5},
    ]
    for body in bad:
        r = client.post("/api/tasks", json=body, headers=auth)
        assert r.status_code == 422, body


def test_patch_bad_status_rejected(client, auth):
    r = client.post(
        "/api/tasks",
        json={"title": "x", "planned_start": _planned(), "planned_minutes": 10},
        headers=auth,
    )
    tid = r.json()["id"]
    r2 = client.patch(f"/api/tasks/{tid}", json={"status": "open"}, headers=auth)
    assert r2.status_code == 422