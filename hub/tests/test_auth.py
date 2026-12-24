"""Auth: optional token (open when unset); public endpoints stay open."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from studyforge_hub.app import create_app

TOKEN = "test-" + "hubkey123"


def test_no_token_configured_is_open(tmp_path):
    # No token configured -> the manage API is open, no unlock needed.
    app = create_app(tmp_path / "t.db", None)
    with TestClient(app) as c:
        assert c.get("/api/tasks").status_code == 200
        assert c.post("/api/tasks", json={
            "title": "x", "planned_start": "2026-12-24T18:00:00+05:30",
            "planned_minutes": 10,
        }).status_code == 201
        assert c.post("/api/sessions/start", json={"device": "x"}).status_code == 201
        # public endpoints stay open too
        assert c.get("/api/widget").status_code == 200
        assert c.get("/api/stats/daily").status_code == 200


def test_missing_token_rejected(client):
    assert client.get("/api/tasks").status_code == 401
    assert client.post("/api/tasks", json={
        "title": "x", "planned_start": "2026-12-24T18:00:00+05:30", "planned_minutes": 10,
    }).status_code == 401


def test_wrong_token_rejected(client):
    r = client.get("/api/tasks", headers={"Authorization": "***"})
    assert r.status_code == 401


def test_public_widget_needs_no_token(client):
    assert client.get("/api/widget").status_code == 200