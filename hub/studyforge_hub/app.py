"""StudyForge hub — FastAPI app factory and all routes."""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import db

WEB_DIR = Path(__file__).resolve().parent / "web"


class TaskIn(BaseModel):
    title: str
    subject: Optional[str] = None
    planned_start: str
    planned_minutes: int


class TaskPatch(BaseModel):
    status: str


class SessionStart(BaseModel):
    device: str
    task_id: Optional[int] = None


class SessionRecord(BaseModel):
    device: str
    started_at: str
    ended_at: str
    task_id: Optional[int] = None


class NoteIn(BaseModel):
    kind: str
    subject: Optional[str] = None
    content: str


def _valid_iso(s: Optional[str]) -> bool:
    if not s:
        return False
    try:
        datetime.fromisoformat(s)
    except ValueError:
        return False
    return True


def _day_of(ts: Optional[str]) -> str:
    return (ts or "")[:10]


def create_app(db_path, token: Optional[str]) -> FastAPI:
    conn = db.connect(db_path)
    app = FastAPI(title="StudyForge hub")

    # public read-only endpoints may be fetched cross-origin (the bar popup
    # runs on a laptop origin and polls the hub directly)
    PUBLIC_PATHS = {"/api/widget", "/api/stats/daily"}

    @app.middleware("http")
    async def cors_public(request, call_next):
        response = await call_next(request)
        if request.url.path in PUBLIC_PATHS:
            response.headers["Access-Control-Allow-Origin"] = "*"
        return response

    def auth(authorization: Optional[str] = Header(None)) -> None:
        # Fail closed: no token configured means every token route is dead.
        if not token:
            raise HTTPException(status_code=503, detail="hub token not configured")
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="missing bearer token")
        if authorization[7:] != token:
            raise HTTPException(status_code=401, detail="invalid token")

    # ---- tasks -----------------------------------------------------------

    @app.get("/api/tasks")
    def list_tasks(
        day: Optional[str] = Query(None, alias="date"),
        authorization: Optional[str] = Header(None),
    ):
        auth(authorization)
        db.reap_interrupted(conn)
        q = "SELECT * FROM tasks"
        args: list = []
        if day:
            q += " WHERE substr(planned_start, 1, 10) = ?"
            args.append(day)
        q += " ORDER BY planned_start"
        return {"tasks": [dict(r) for r in conn.execute(q, args)]}

    @app.post("/api/tasks", status_code=201)
    def create_task(body: TaskIn, authorization: Optional[str] = Header(None)):
        auth(authorization)
        if not body.title.strip():
            raise HTTPException(422, "title is required")
        if not _valid_iso(body.planned_start):
            raise HTTPException(422, "planned_start must be ISO-8601")
        if body.planned_minutes <= 0:
            raise HTTPException(422, "planned_minutes must be positive")
        cur = conn.execute(
            "INSERT INTO tasks(title, subject, planned_start, planned_minutes, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (body.title.strip(), body.subject, body.planned_start,
             body.planned_minutes, db.now_ist()),
        )
        conn.commit()
        return {"id": cur.lastrowid}

    @app.patch("/api/tasks/{task_id}")
    def patch_task(
        task_id: int, body: TaskPatch, authorization: Optional[str] = Header(None)
    ):
        auth(authorization)
        if body.status not in ("done", "skipped"):
            raise HTTPException(422, "status must be 'done' or 'skipped'")
        row = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "no such task")
        conn.execute(
            "UPDATE tasks SET status = ?, done_at = ? WHERE id = ?",
            (body.status, db.now_ist(), task_id),
        )
        conn.commit()
        return {"ok": True}

    # ---- sessions ----------------------------------------------------------

    @app.post("/api/sessions/start", status_code=201)
    def session_start(body: SessionStart, authorization: Optional[str] = Header(None)):
        auth(authorization)
        db.reap_interrupted(conn)
        if not body.device.strip():
            raise HTTPException(422, "device is required")
        if body.task_id is not None:
            t = conn.execute("SELECT id FROM tasks WHERE id = ?", (body.task_id,)).fetchone()
            if t is None:
                raise HTTPException(422, "unknown task_id")
        active = conn.execute(
            "SELECT id FROM sessions WHERE device = ? AND status = 'active'",
            (body.device.strip(),),
        ).fetchone()
        if active is not None:
            raise HTTPException(409, "a session is already active for this device")
        now = db.now_ist()
        cur = conn.execute(
            "INSERT INTO sessions(started_at, device, task_id, last_heartbeat)"
            " VALUES (?, ?, ?, ?)",
            (now, body.device.strip(), body.task_id, now),
        )
        conn.commit()
        return {"id": cur.lastrowid}

    @app.post("/api/sessions/{session_id}/heartbeat")
    def session_heartbeat(
        session_id: int, authorization: Optional[str] = Header(None)
    ):
        auth(authorization)
        cur = conn.execute(
            "UPDATE sessions SET last_heartbeat = ? WHERE id = ? AND status = 'active'",
            (db.now_ist(), session_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "no active session with that id")
        return {"ok": True}

    @app.post("/api/sessions/{session_id}/end")
    def session_end(session_id: int, authorization: Optional[str] = Header(None)):
        auth(authorization)
        row = conn.execute(
            "SELECT status FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "no such session")
        if row["status"] != "active":
            raise HTTPException(409, "session is not active")
        conn.execute(
            "UPDATE sessions SET status = 'ended', ended_at = ? WHERE id = ?",
            (db.now_ist(), session_id),
        )
        conn.commit()
        return {"ok": True}

    @app.post("/api/sessions/record", status_code=201)
    def session_record(body: SessionRecord, authorization: Optional[str] = Header(None)):
        """Complete an offline session in one shot (console outbox replay)."""
        auth(authorization)
        if not _valid_iso(body.started_at) or not _valid_iso(body.ended_at):
            raise HTTPException(422, "timestamps must be ISO-8601")
        if db._parse(body.ended_at) < db._parse(body.started_at):
            raise HTTPException(422, "ended_at before started_at")
        if body.task_id is not None:
            t = conn.execute("SELECT id FROM tasks WHERE id = ?", (body.task_id,)).fetchone()
            if t is None:
                raise HTTPException(422, "unknown task_id")
        if not body.device.strip():
            raise HTTPException(422, "device is required")
        cur = conn.execute(
            "INSERT INTO sessions(started_at, ended_at, device, task_id, status, last_heartbeat)"
            " VALUES (?, ?, ?, ?, 'ended', ?)",
            (body.started_at, body.ended_at, body.device.strip(),
             body.task_id, body.ended_at),
        )
        conn.commit()
        return {"id": cur.lastrowid}

    @app.get("/api/sessions")
    def list_sessions(
        day: Optional[str] = Query(None, alias="date"),
        authorization: Optional[str] = Header(None),
    ):
        auth(authorization)
        db.reap_interrupted(conn)
        q = "SELECT * FROM sessions"
        args: list = []
        if day:
            q += " WHERE substr(started_at, 1, 10) = ?"
            args.append(day)
        q += " ORDER BY started_at DESC"
        return {"sessions": [dict(r) for r in conn.execute(q, args)]}

    # ---- notes ---------------------------------------------------------------

    @app.post("/api/notes", status_code=201)
    def create_note(body: NoteIn, authorization: Optional[str] = Header(None)):
        auth(authorization)
        if body.kind not in ("wrong", "difficult"):
            raise HTTPException(422, "kind must be 'wrong' or 'difficult'")
        if not body.content.strip():
            raise HTTPException(422, "content is required")
        cur = conn.execute(
            "INSERT INTO notes(kind, subject, content, created_at) VALUES (?, ?, ?, ?)",
            (body.kind, body.subject, body.content.strip(), db.now_ist()),
        )
        conn.commit()
        return {"id": cur.lastrowid}

    @app.get("/api/notes")
    def list_notes(authorization: Optional[str] = Header(None)):
        auth(authorization)
        return {
            "notes": [dict(r) for r in conn.execute("SELECT * FROM notes ORDER BY id DESC")]
        }

    # ---- public endpoints ------------------------------------------------------

    @app.get("/api/widget")
    def widget():
        db.reap_interrupted(conn)
        now = datetime.now(db.IST)
        today = now.date().isoformat()
        studied = 0.0
        for r in conn.execute("SELECT started_at, ended_at, status FROM sessions"):
            if _day_of(r["started_at"]) != today:
                continue
            if r["status"] == "active":
                studied += db.duration_minutes(r["started_at"], None)
            elif r["ended_at"]:
                studied += db.duration_minutes(r["started_at"], r["ended_at"])
        planned = 0
        tasks_today = []
        for r in conn.execute(
            "SELECT title, subject, planned_start, planned_minutes, status, done_at"
            " FROM tasks"
        ):
            if _day_of(r["planned_start"]) != today:
                continue
            planned += r["planned_minutes"]
            tasks_today.append(
                {
                    "title": r["title"],
                    "subject": r["subject"],
                    "planned_start": r["planned_start"],
                    "planned_minutes": r["planned_minutes"],
                    "status": r["status"],
                    "done_at": r["done_at"],
                }
            )
        tasks_today.sort(key=lambda t: t["planned_start"])
        srow = conn.execute(
            "SELECT started_at, device, task_id FROM sessions"
            " WHERE status = 'active' LIMIT 1"
        ).fetchone()
        active_session = None
        if srow is not None:
            ttitle = None
            if srow["task_id"] is not None:
                trow = conn.execute(
                    "SELECT title FROM tasks WHERE id = ?", (srow["task_id"],)
                ).fetchone()
                ttitle = trow["title"] if trow else None
            active_session = {
                "started_at": srow["started_at"],
                "device": srow["device"],
                "task_id": srow["task_id"],
                "task_title": ttitle,
            }
        next_task = None
        best = None
        for r in conn.execute(
            "SELECT title, subject, planned_start, planned_minutes FROM tasks"
            " WHERE status = 'open'"
        ):
            try:
                ps = db._parse(r["planned_start"])
            except (ValueError, TypeError):
                continue
            if ps > now and (best is None or ps < best[0]):
                best = (ps, r)
        if best is not None:
            delta_min = (best[0] - now).total_seconds() / 60.0
            next_task = {
                "title": best[1]["title"],
                "subject": best[1]["subject"],
                "planned_start": best[1]["planned_start"],
                "starts_in_minutes": max(0, math.ceil(delta_min)),
                "planned_minutes": best[1]["planned_minutes"],
            }
        return {
            "studied_minutes_today": int(round(studied)),
            "planned_minutes_today": planned,
            "tasks_today": tasks_today,
            "active_session": active_session,
            "next_task": next_task,
            "server_time": now.isoformat(),
        }

    @app.get("/api/stats/daily")
    def stats_daily(
        day_from: Optional[str] = Query(None, alias="from"),
        day_to: Optional[str] = Query(None, alias="to"),
    ):
        now = datetime.now(db.IST)
        try:
            to_d = datetime.strptime(day_to, "%Y-%m-%d").date() if day_to else now.date()
            from_d = (
                datetime.strptime(day_from, "%Y-%m-%d").date()
                if day_from
                else to_d - timedelta(days=13)
            )
        except ValueError:
            raise HTTPException(422, "dates must be YYYY-MM-DD")
        if from_d > to_d or (to_d - from_d).days > 365:
            raise HTTPException(422, "invalid date range")
        db.reap_interrupted(conn)
        tasks_rows = [dict(r) for r in conn.execute("SELECT done_at, status FROM tasks")]
        sess_rows = [
            dict(r) for r in conn.execute("SELECT started_at, ended_at, status FROM sessions")
        ]
        out = []
        d = from_d
        while d <= to_d:
            ds = d.isoformat()
            tasks_done = sum(
                1
                for t in tasks_rows
                if t["status"] == "done" and t["done_at"] and _day_of(t["done_at"]) == ds
            )
            minutes = 0.0
            for s in sess_rows:
                if _day_of(s["started_at"]) != ds:
                    continue
                if s["status"] == "active":
                    minutes += db.duration_minutes(s["started_at"], None)
                elif s["ended_at"]:
                    minutes += db.duration_minutes(s["started_at"], s["ended_at"])
            out.append(
                {"date": ds, "tasks_done": tasks_done, "minutes_studied": int(round(minutes))}
            )
            d += timedelta(days=1)
        return out

    # ---- website ---------------------------------------------------------------

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/manage", include_in_schema=False)
    def manage():
        return FileResponse(WEB_DIR / "manage.html")

    @app.get("/paper.css", include_in_schema=False)
    def paper_css():
        return FileResponse(WEB_DIR / "paper.css", media_type="text/css")

    return app