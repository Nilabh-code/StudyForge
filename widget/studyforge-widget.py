#!/usr/bin/env python3
"""StudyForge waybar widget.

Polls the hub's public /api/widget endpoint and prints one waybar
custom-module JSON object per poll, forever. Stdlib only.

Usage: studyforge-widget --url http://127.0.0.1:8350
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request

POLL_SECONDS = 15


def render(widget: dict) -> dict:
    """Map a /api/widget payload to a waybar custom-module object."""
    minutes = int(widget.get("studied_minutes_today", 0))
    today = f"{minutes}m studied"
    if widget.get("active_session"):
        return {
            "text": f"\U0001f4d6 studying \u00b7 {today}",
            "tooltip": "Study session running",
            "class": "studying",
        }
    nt = widget.get("next_task")
    if nt:
        return {
            "text": (
                f"\U0001f4da {nt['title']} in {nt['starts_in_minutes']}m "
                f"({nt['planned_minutes']}m) \u00b7 {today}"
            ),
            "tooltip": (
                f"Next: {nt['title']} \u2014 starts in {nt['starts_in_minutes']} "
                f"minutes, runs {nt['planned_minutes']} minutes"
            ),
            "class": "idle",
        }
    return {
        "text": f"\U0001f634 no upcoming task \u00b7 {today}",
        "tooltip": "No scheduled task",
        "class": "idle",
    }


def fetch(url: str):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def main() -> None:
    ap = argparse.ArgumentParser(description="StudyForge waybar widget")
    ap.add_argument("--url", required=True, help="hub base url, e.g. http://127.0.0.1:8350")
    args = ap.parse_args()
    endpoint = args.url.rstrip("/") + "/api/widget"
    while True:
        data = fetch(endpoint)
        if data is None:
            obj = {
                "text": "\U0001f4e1 hub unreachable",
                "tooltip": "StudyForge hub not reachable",
                "class": "error",
            }
        else:
            obj = render(data)
        print(json.dumps(obj), flush=True)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()