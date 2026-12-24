"""StudyForge console — local FastAPI app: study UI + hub sync endpoints."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .controller import SessionController

WEB = Path(__file__).resolve().parent / "web"
DEFAULT_STATE = os.path.expanduser("~/.local/state/studyforge")


def _env(name: str) -> Optional[str]:
    if name in os.environ:
        return str(os.environ[name])
    return None


class StartBody(BaseModel):
    task_id: Optional[int] = None


def create_console(
    hub_url: Optional[str] = None,
    token: Optional[str] = None,
    blocker_cmd: Optional[str] = None,
    transport: Optional[httpx.BaseTransport] = None,
    state_dir: Optional[str] = None,
) -> FastAPI:
    hub_url = hub_url if hub_url is not None else (_env("STUDYFORGE_HUB_URL") or "")
    token = token if token is not None else (_env("STUDYFORGE_TOKEN") or "")
    blocker_cmd = blocker_cmd or "/usr/libexec/studyforge-blocker"
    state = Path(state_dir or _env("STUDYFORGE_STATE") or DEFAULT_STATE)
    state.mkdir(parents=True, exist_ok=True)
    cache = state / "cache.json"

    controller = SessionController(
        hub_url,
        token,
        blocker_cmd=blocker_cmd,
        heartbeat_path=str(state / "heartbeat"),
        outbox_path=str(state / "outbox.db"),
        transport=transport,
    )

    def _fetch_today() -> list:
        if controller.hub_url:
            try:
                with httpx.Client(
                    base_url=controller.hub_url,
                    timeout=5,
                    transport=controller.transport,
                ) as c:
                    r = c.get("/api/tasks", headers=controller._headers())
                    if r.status_code == 200:
                        tasks = r.json().get("tasks", [])
                        cache.write_text(json.dumps(tasks))
                        return tasks
            except Exception:
                pass
        if cache.exists():
            try:
                return json.loads(cache.read_text())
            except Exception:
                pass
        return []

    def sync_loop() -> None:
        while True:
            try:
                controller.sync_once()
            except Exception:
                pass
            time.sleep(30)

    app = FastAPI(title="StudyForge console")
    threading.Thread(target=sync_loop, daemon=True).start()

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(WEB / "console.html")

    @app.get("/console.css", include_in_schema=False)
    def css():
        return FileResponse(WEB / "console.css", media_type="text/css")

    @app.get("/api/state")
    def state_endpoint():
        return controller.state()

    @app.get("/api/today")
    def today_endpoint():
        return {"tasks": _fetch_today()}

    @app.post("/api/session/start")
    def session_start(body: StartBody):
        return controller.start(body.task_id)

    @app.post("/api/session/end")
    def session_end():
        return controller.stop()

    return app