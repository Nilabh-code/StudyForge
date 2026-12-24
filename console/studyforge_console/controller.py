"""Session controller: hub session lifecycle, blocker arming, heartbeats.

- start(): creates the hub session (or remembers an offline start), arms the
  blocker, writes the safety heartbeat file, spawns the heartbeat thread.
- stop(): ends the hub session (or spools an offline record), disarms the
  blocker.
- sync_once(): drains the outbox (offline session records) to the hub.
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional
from zoneinfo import ZoneInfo

import httpx

from .hubsync import Outbox

IST = ZoneInfo("Asia/Kolkata")
HEARTBEAT_INTERVAL = 30


class SessionController:
    def __init__(
        self,
        hub_url: str,
        token: str,
        blocker_cmd: Optional[str] = None,
        heartbeat_path: Optional[str] = None,
        outbox_path: Optional[str] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ):
        self.hub_url = (hub_url or "").rstrip("/")
        self.token = token
        self.blocker_cmd = blocker_cmd
        self.heartbeat_path = Path(heartbeat_path) if heartbeat_path else None
        self.outbox_path = outbox_path or os.path.expanduser(
            "~/.local/state/studyforge/outbox.db"
        )
        self.outbox = Outbox(self.outbox_path)
        self.transport = transport
        self.use_sudo = True
        self.session_id: Optional[int] = None
        self.device = os.uname().nodename
        self.started_at: Optional[str] = None
        self._offline: Optional[dict] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_evt = threading.Event()
        self._lock = threading.Lock()

    # ---- hub plumbing ------------------------------------------------------

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self.hub_url, timeout=5, transport=self.transport)

    def _post(self, path: str, json_body: dict) -> Optional[httpx.Response]:
        if not self.hub_url:
            return None
        try:
            with self._client() as c:
                return c.post(path, json=json_body, headers=self._headers())
        except httpx.HTTPError:
            return None

    # ---- blocker -----------------------------------------------------------

    def _blocker(self, verb: str) -> None:
        if not self.blocker_cmd or not os.path.exists(self.blocker_cmd):
            return
        argv = [self.blocker_cmd, verb]
        if self.use_sudo:
            # sudoers grants NOPASSWD for exactly apply/remove/status
            argv = ["sudo", "-n", *argv]
        try:
            subprocess.run(argv, check=False, timeout=60)
        except Exception:
            pass

    def _touch_heartbeat(self) -> None:
        if not self.heartbeat_path:
            return
        try:
            self.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
            self.heartbeat_path.write_text(str(time.time()))
        except OSError:
            pass

    # ---- session -----------------------------------------------------------

    def start(self, task_id: Optional[int] = None) -> dict:
        with self._lock:
            if self.session_id is not None or self._offline is not None:
                return {"ok": False, "error": "session already running"}
            r = self._post(
                "/api/sessions/start", {"device": self.device, "task_id": task_id}
            )
            if r is not None and r.status_code != 201:
                # hub reachable but refused (bad token, device already has an
                # active session, ...) — surface it instead of arming the
                # lockdown for a session the hub does not know about
                detail = ""
                try:
                    detail = str(r.json().get("detail", ""))[:120]
                except Exception:
                    pass
                suffix = f": {detail}" if detail else ""
                return {"ok": False, "error": f"hub refused start ({r.status_code}){suffix}"}
            if r is None:
                self._offline = {"task_id": task_id}
            else:
                self.session_id = r.json()["id"]
            self.started_at = datetime.now(IST).isoformat()
            self._touch_heartbeat()
            self._blocker("apply")
            self._stop_evt.clear()
            self._thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
            self._thread.start()
            return {"ok": True, "session_id": self.session_id, "offline": r is None}

    def _heartbeat_loop(self) -> None:
        while not self._stop_evt.wait(HEARTBEAT_INTERVAL):
            self._touch_heartbeat()
            if self.session_id is not None and self._offline is None:
                self._post(f"/api/sessions/{self.session_id}/heartbeat", {})

    def stop(self) -> dict:
        with self._lock:
            self._stop_evt.set()
            if self._thread is not None:
                self._thread.join(timeout=2)
                self._thread = None
            sid = self.session_id
            offline = self._offline
            started_at = self.started_at
            self.session_id = None
            self._offline = None
            self.started_at = None
            if offline is not None:
                ended = datetime.now(IST).isoformat()
                self.outbox.add(
                    "session_record",
                    {
                        "device": self.device,
                        "started_at": started_at,
                        "ended_at": ended,
                        "task_id": offline.get("task_id"),
                    },
                )
            elif sid is not None:
                r = self._post(f"/api/sessions/{sid}/end", {})
                if r is None:
                    self.outbox.add(
                        "session_end", {"device": self.device, "session_id": sid}
                    )
            self._touch_heartbeat()
            self._blocker("remove")
            return {"ok": True}

    def state(self) -> dict:
        return {
            "active": self.session_id is not None or self._offline is not None,
            "session_id": self.session_id,
            "offline": self._offline is not None,
            "started_at": self.started_at,
            "outbox_pending": self.outbox.pending(),
        }

    # ---- outbox sync ---------------------------------------------------------

    def sync_once(self) -> int:
        def send(etype: str, payload: dict) -> bool:
            if etype == "session_record":
                r = self._post("/api/sessions/record", payload)
                return r is not None and r.status_code == 201
            if etype == "session_end":
                sid = payload.get("session_id")
                r = self._post(f"/api/sessions/{sid}/end", {})
                # 409: already ended/reaped — nothing left to do; treat as delivered
                return r is not None and r.status_code in (200, 404, 409)
            return False

        return self.outbox.drain(send)