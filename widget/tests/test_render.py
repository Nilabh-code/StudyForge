"""Widget render mapping + fetch failure path."""
from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "widget" / "studyforge-widget.py"
spec = importlib.util.spec_from_file_location("sfgwidget", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
render = mod.render


def test_active_session():
    d = render({"studied_minutes_today": 42, "next_task": None, "active_session": True})
    assert "studying" in d["text"]
    assert "42m" in d["text"]
    assert d["class"] == "studying"


def test_next_task_counts_down_and_duration():
    d = render({
        "studied_minutes_today": 10,
        "next_task": {"title": "Physics", "starts_in_minutes": 25, "planned_minutes": 60},
        "active_session": False,
    })
    assert "Physics" in d["text"]
    assert "25m" in d["text"]
    assert "60m" in d["text"]
    assert "10m studied" in d["text"]
    assert d["class"] == "idle"


def test_no_upcoming_task():
    d = render({"studied_minutes_today": 5, "next_task": None, "active_session": False})
    assert "5m" in d["text"]
    assert "no upcoming" in d["text"].lower()


def test_fetch_unreachable_returns_none():
    assert mod.fetch("http://127.0.0.1:1/api/widget") is None