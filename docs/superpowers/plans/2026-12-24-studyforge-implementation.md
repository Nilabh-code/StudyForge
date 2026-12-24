# StudyForge Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build StudyForge — laptop-local study console + blocker on the 2nd laptop, Pi hub holding tasks/sessions/notes, public progress dashboard for Nilabh's mom, waybar widget on both laptops.

**Architecture:** Thin Python clients (console, widget) talk to one FastAPI+SQLite hub on the Pi. Blocking is two laptop-local pieces: a dnsmasq domain allowlist on 127.0.0.1:53 plus an nftables output lockdown applied only during study mode, driven by a sudoers-authorized root helper (`sudo -n`, NOPASSWD limited to apply/remove/status) with a user-timer safety release.

**Tech Stack:** Python 3.13 (uv venvs), FastAPI + uvicorn, stdlib sqlite3, dnsmasq, nftables, polkit, waybar custom module, systemd user units on the Pi.

**Spec:** `docs/superpowers/specs/2026-12-24-studyhub-design.md` — product renamed **StudyHub → StudyForge** at build time; architecture unchanged.

**Naming:** package `studyforge_hub`, `studyforge_console`; root helper `/usr/libexec/studyforge-blocker`; systemd units `studyforge.service` (hub, Pi), `studyforge-safety.{service,timer}` (laptop); GitHub repo `Nilabh-code/StudyForge` (public).

## Global Constraints

- All timestamps stored and displayed in IST (`zoneinfo.ZoneInfo("Asia/Kolkata")`), ISO-8601 strings in SQLite.
- PAPER palette everywhere UI: bg `#FAF3E7` halftone, ink `#141414` borders (2px) + hard offset shadows, accent `#F0561D`. No dark glassmorphism.
- Hub token endpoints fail CLOSED: missing `STUDYHUB_DEVICE_TOKEN` env or wrong bearer → 401/503, never open.
- Public (no token): `GET /api/widget`, `GET /api/stats/daily`, `GET /`, `GET /manage` (HTML only).
- Hub listens `0.0.0.0:8350`; console listens `127.0.0.1:8351` only.
- Whitelist v1 domains (dnsmasq): youtube.com, ytimg.com, googlevideo.com, pw.live, chatgpt.com, openai.com, oaiusercontent.com, qwen.ai (+ subdomains each).
- Lockdown allows: lo, established/related, LAN 192.168.0.0/16, tailnet 100.64.0.0/10, DNS to 127.0.0.1; drops everything else incl. direct :53 and IPv6 new flows.
- Safety release: max lock 4 h (14400 s); heartbeat file stale > 120 s → auto-remove.
- Session heartbeat every 30 s; heartbeat older than 90 s → session reaped as `interrupted`, `ended_at = last heartbeat`.
- Tests: `pytest`, run from repo root with each package's venv on path; no live nft/dnsmasq in CI (print/dry-run modes only).

## Review Focus

- Wrong/missing token must never leak writes or read other devices' data — pinned in Task 4 tests.
- A session whose laptop dies must not lock Nilabh out forever — pinned in Task 8 safety test + Task 2 reap test.
- `planned_minutes <= 0` or malformed `planned_start` must be rejected, not stored — Task 1 tests.
- Widget math across midnight IST must not go negative — Task 3 tests.
- Two concurrent sessions on one device must be rejected (409) so minutes aren't double-counted — Task 2 tests.

## File Structure

```
hub/
  pyproject.toml                     — package studyforge_hub, deps fastapi uvicorn
  studyforge_hub/__init__.py
  studyforge_hub/db.py               — schema, connect(), now_ist(), reap_interrupted()
  studyforge_hub/app.py              — FastAPI app factory create_app(db_path, token), all routes
  studyforge_hub/__main__.py         — uvicorn entry, env STUDYHUB_DB/STUDYHUB_DEVICE_TOKEN
  studyforge_hub/web/
    index.html                       — mom dashboard (public)
    manage.html                      — Nilabh manage view (token login in-page)
    paper.css                        — shared PAPER styles
  tests/
    conftest.py                      — app+db fixtures (client, tmp db, token)
    test_tasks.py test_sessions.py test_notes.py test_widget.py test_stats.py test_auth.py
console/
  pyproject.toml                     — package studyforge_console, deps fastapi uvicorn httpx
  studyforge_console/__init__.py
  studyforge_console/hubsync.py      — Outbox class (sqlite spool + ordered sync)
  studyforge_console/controller.py   — SessionController: start/heartbeat/end, blocker arm/disarm, heartbeat file
  studyforge_console/app.py          — local FastAPI: UI + /api/today /api/state /api/session/*
  studyforge_console/__main__.py
  studyforge_console/web/console.html
  studyforge_console/web/console.css
  tests/
    conftest.py                      — fake hub transport, blocker recorder
    test_outbox.py test_controller.py
blocker/
  studyforge-blocker.sh              — apply|remove|status|print (root, via pkexec)
  studyforge-dnsmasq.conf            — allowlist dnsmasq config
  dnsmasq-studyforge.service         — systemd system unit for the allowlist instance
  90-studyforge.rules                — polkit rule: passwordless pkexec of the helper
  studyforge-safety.sh               — user-side safety checker
  studyforge-safety.service studyforge-safety.timer
  install-blocker.sh                 — idempotent laptop blocker install
widget/
  studyforge-widget.py               — poll /api/widget, print waybar JSON lines
  studyforge.jsonc                   — waybar module snippet
  install-widget.sh                  — idempotent widget install (prints manual patch if needed)
deploy/
  install-pi.sh                      — venv + user unit + funnel path with backup/restore
  install-laptop.sh                  — full 2nd-laptop install (calls blocker + widget installs)
  launcher                           — ~/.local/bin/studyforge-console: server + fullscreen chromium
README.md
docs/superpowers/{specs,plans}/...
```

---

### Task 1: Hub — database + tasks API

**Files:**
- Create: `hub/pyproject.toml`, `hub/studyforge_hub/__init__.py`, `hub/studyforge_hub/db.py`, `hub/studyforge_hub/app.py`, `hub/studyforge_hub/__main__.py`
- Test: `hub/tests/conftest.py`, `hub/tests/test_tasks.py`

**Interfaces:**
- Produces: `db.connect(path) -> sqlite3.Connection` (schema applied), `db.now_ist() -> str`, `create_app(db_path: str|Path, token: str|None) -> FastAPI`, routes `GET/POST /api/tasks`, `PATCH /api/tasks/{id}`.
- Task row: `(id, title, subject, planned_start, planned_minutes, status, created_at, done_at)`.
- `POST /api/tasks` body: `{title: str, subject?: str, planned_start: ISO str, planned_minutes: int>0}` → 201 `{id}`.
- `GET /api/tasks?date=YYYY-MM-DD` → `{tasks: [row dicts]}` (rows whose `planned_start` date == date).
- `PATCH /api/tasks/{id}` body `{status: "done"|"skipped"}` → sets status + `done_at=now_ist()`; other statuses → 422.
- Validation: missing title / bad planned_start / planned_minutes <= 0 → 422.

- [ ] Step 1: failing tests in `test_tasks.py`: create+list roundtrip; date filter excludes other days; `PATCH` done sets `done_at`; invalid inputs → 422.
- [ ] Step 2: run `pytest hub/tests/test_tasks.py` → FAIL (module missing).
- [ ] Step 3: implement `db.py` (schema above, WAL off, `check_same_thread=False`), `app.py` with bearer auth dependency used by all non-public routes.
- [ ] Step 4: tests PASS. Step 5: commit `feat(hub): tasks API`.

### Task 2: Hub — sessions API + interrupt reaping

**Files:** Modify `hub/studyforge_hub/{db.py,app.py}`; Test `hub/tests/test_sessions.py`

**Interfaces:**
- Consumes: Task 1 app factory + db.
- Produces: `db.reap_interrupted(conn) -> int` (marks active sessions with `last_heartbeat` older than 90 s as `interrupted`, `ended_at=last_heartbeat`), routes:
  - `POST /api/sessions/start {device: str, task_id?: int}` → 201 `{id}`; second active session for same device → 409; unknown task_id → 422.
  - `POST /api/sessions/{id}/heartbeat` → 200 (404 unknown id); updates `last_heartbeat=now_ist()`.
  - `POST /api/sessions/{id}/end` → sets `ended_at=now_ist()`, `status=ended` (already ended → 409).
  - `GET /api/sessions?date=` → sessions whose `started_at` date == date.

- [ ] Step 1: failing tests: start→heartbeat→end lifecycle; 409 on duplicate active per device; reap turns stale session interrupted with `ended_at==last_heartbeat`; `GET /api/sessions?date` filter.
- [ ] Step 2: run → FAIL. Step 3: implement. Step 4: PASS. Step 5: commit `feat(hub): sessions API`.

### Task 3: Hub — notes, widget, stats

**Files:** Modify `hub/studyforge_hub/app.py`; Test `hub/tests/test_notes.py`, `test_widget.py`, `test_stats.py`

**Interfaces:**
- `GET/POST /api/notes` (token): POST `{kind: "wrong"|"difficult", subject?: str, content: str}` → 201; other kind → 422. GET → `{notes: [...]}` newest first.
- `GET /api/widget` (public) → `{studied_minutes_today: int, next_task: {title, starts_in_minutes: int, planned_minutes} | null, active_session: bool}`. `studied_minutes_today` sums ended-session durations started today IST + active-session elapsed (capped at now). `next_task` = earliest `open` task with `planned_start > now`; `starts_in_minutes = ceil(delta/60)`, never negative.
- `GET /api/stats/daily?from=&to=` (public) → `[{date, tasks_done: int, minutes_studied: int}]`; `tasks_done` counts tasks with `status=done` and `date(done_at)==day`; `minutes_studied` sums durations of sessions started that day.

- [ ] Step 1: failing tests incl. midnight-crossing widget math (insert session yesterday 23:50 IST lasting 20 min → today's total excludes it).
- [ ] Step 2: run → FAIL. Step 3: implement. Step 4: PASS. Step 5: commit `feat(hub): notes, widget, stats`.

### Task 4: Hub — auth hardening + packaging

**Files:** Modify `hub/studyforge_hub/app.py`, `hub/pyproject.toml`; Test `hub/tests/test_auth.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `create_app` refuses token routes with 503 when env token is None/empty; wrong bearer → 401; `python -m studyforge_hub` serves on `HOST:PORT` (default 0.0.0.0:8350), reads `STUDYHUB_DB` (default `./studyforge.db`), mounts `web/` HTML at `/` and `/manage`.

- [ ] Step 1: failing tests: no token configured → 401 on `/api/tasks` and public `/api/widget` still 200; wrong token → 401.
- [ ] Step 2: run → FAIL. Step 3: implement + `pyproject.toml` (deps: fastapi, uvicorn; pytest dev). Step 4: full hub suite PASS. Step 5: commit `feat(hub): auth fail-closed + packaging`.

### Task 5: Website — mom dashboard + manage view

**Files:** Create `hub/studyforge_hub/web/{index.html,manage.html,paper.css}`; Modify `app.py` (static mounts)

**Interfaces:**
- Consumes: `/api/stats/daily`, `/api/widget` (index.html); `/api/tasks`, `/api/notes`, `/api/sessions` with bearer entry box (manage.html, token kept in sessionStorage only).
- index.html: PAPER bars — tasks-done and minutes-studied per day for last 14 days, today's numbers, streak count. Pure vanilla JS + fetch, no build step.
- manage.html: task list w/ add form (title, subject, planned_start datetime-local, minutes), mark done/skip buttons; notes form (kind select, subject, content) + notes list; today's sessions.

- [ ] Step 1: implement both pages + css. Step 2: `uvicorn` smoke: `curl -s localhost:8350/ | grep -c 'studyforge'` → ≥1; `/manage` serves. Step 3: commit `feat(web): dashboard + manage views`.

### Task 6: Console — outbox + session controller

**Files:** Create `console/pyproject.toml`, `console/studyforge_console/{__init__.py,hubsync.py,controller.py,__main__.py}`; Test `console/tests/{conftest.py,test_outbox.py,test_controller.py}`

**Interfaces:**
- Consumes: hub API from Tasks 1–4 (base url + token configurable via env `STUDYFORGE_HUB_URL`, `STUDYFORGE_TOKEN`).
- Produces:
  - `hubsync.Outbox(path: str)` — `.add(event_type: str, payload: dict)`, `.drain(send: Callable[[str, dict], bool]) -> int` (sends oldest-first, removes only on success, returns count sent), `.pending() -> int`. Events stored `(id, event_type, payload_json, created_at)`.
  - `controller.SessionController(hub_url, token, blocker_cmd: str|None, heartbeat_path: str)` — `.start(task_id: int|None) -> dict` (POST start, arm blocker, write heartbeat file, spawn 30 s heartbeat thread), `.stop() -> dict` (end on hub or outbox-add, disarm, stop thread), `.state() -> dict` for UI. Blocker arm = `subprocess.run([pkexec, blocker_cmd, "apply"])` only if `blocker_cmd` path exists; else no-op logged. Heartbeat thread also touches `heartbeat_path` each tick.
- Outbox spools `session_start`/`session_end` when hub unreachable; `sync_once()` drains after connectivity returns.

- [ ] Step 1: failing tests: outbox ordering + drain-only-on-success; controller start arms recorded blocker cmd + writes heartbeat file; stop disarms; hub-down start still records outbox event.
- [ ] Step 2: run → FAIL. Step 3: implement. Step 4: PASS. Step 5: commit `feat(console): outbox + session controller`.

### Task 7: Console — study UI + app server

**Files:** Create `console/studyforge_console/{app.py,web/console.html,web/console.css}`

**Interfaces:**
- Consumes: Task 6 controller + outbox.
- Produces: FastAPI on 127.0.0.1:8351 — `GET /` serves console.html; `GET /api/today` (hub tasks, cached copy in `~/.local/state/studyforge/cache.json` shown when hub down); `GET /api/state` (controller.state()); `POST /api/session/start {task_id?}`; `POST /api/session/end`; background thread drains outbox every 30 s.
- UI: fullscreen PAPER study screen — today's task list (title, planned window, duration), pick task → huge count-up timer + start/stop; session log; connection badge (hub online/offline).

- [ ] Step 1: implement. Step 2: smoke with mocked hub env var unset → page serves, `/api/state` returns idle JSON. Step 3: commit `feat(console): study UI`.

### Task 8: Blocker — nft helper + dnsmasq + polkit + safety

**Files:** Create `blocker/{studyforge-blocker.sh,studyforge-dnsmasq.conf,dnsmasq-studyforge.service,90-studyforge.rules,studyforge-safety.sh,studyforge-safety.service,studyforge-safety.timer,install-blocker.sh}`; Test `blocker/tests/test_blocker_render.py`

**Interfaces:**
- `studyforge-blocker.sh apply|remove|status|print` (root): `print` emits the exact nft ruleset + resolv.conf plan for dry runs; `apply` backs up `/etc/resolv.conf` → `/etc/resolv.conf.studyforge-bak`, points it at 127.0.0.1, installs `table inet studyforge` output chain (accept lo/established/LAN/tailnet/local-DNS, drop rest incl. ip6 new flows), writes `/var/lib/studyforge/lock` containing apply epoch; `remove` flushes table, restores resolv.conf, removes lock. Idempotent both ways.
- `studyforge-dnsmasq.conf`: listen 127.0.0.1:53, `address=/#/` default NXDOMAIN, `server=/D/1.1.1.1` per whitelist domain.
- `90-studyforge.rules`: polkit YES for `subject.user == "nilabh"` running `program` starting `/usr/libexec/studyforge-blocker`.
- `studyforge-safety.sh` (user, via 60 s timer): if lock exists and (`now - apply_epoch > 14400` or heartbeat file mtime older than 120 s) → `pkexec studyforge-blocker remove`; logs to `~/.local/state/studyforge/safety.log`.
- `install-blocker.sh`: pkexec pacman dnsmasq nftables; install files; enable `dnsmasq-studyforge.service` + user safety timer; verify `pkexec /usr/libexec/studyforge-blocker status` runs without prompt.

- [ ] Step 1: failing test: `print` output contains drop policy, LAN+tailnet accepts, local-DNS accept, and all 8 whitelist domains in the dnsmasq conf.
- [ ] Step 2: run → FAIL. Step 3: implement scripts. Step 4: PASS. Step 5: commit `feat(blocker): laptop-local lockdown`.

### Task 9: Widget — waybar module

**Files:** Create `widget/{studyforge-widget.py,studyforge.jsonc,install-widget.sh}`; Test `widget/tests/test_render.py`

**Interfaces:**
- Consumes: `GET /api/widget` (public).
- Produces: `studyforge-widget.py --url BASE` loop printing one waybar JSON object per poll: `{"text": ..., "tooltip": ..., "class": "studying"|"idle"}`. Render rules: active session → `📖 studying {m}m`; next task within 24 h → `📚 {title} in {X}m ({dur}m)`; always append `· {today}m studied`. Pure function `render(widget_json: dict, now: datetime) -> dict` for tests.
- `install-widget.sh`: copy to `~/.local/bin`, write `~/.config/waybar/studyforge.jsonc`, patch config include if pattern found else print manual instructions.

- [ ] Step 1: failing tests: render mapping for each state incl. missing next_task and hub error line.
- [ ] Step 2: run → FAIL. Step 3: implement. Step 4: PASS. Step 5: commit `feat(widget): waybar module`.

### Task 10: Deploy scripts + README + push

**Files:** Create `deploy/{install-pi.sh,install-laptop.sh,launcher}`, `README.md`, `.gitignore`

**Interfaces:**
- `install-pi.sh`: uv venv in `hub/.venv`, install package, generate token into `~/.config/studyforge/token` (600), write `~/.config/systemd/user/studyforge.service`, enable+linger; tailscale step: back up `serve status --json` to `~/studyforge-serve-backup-*.json`, read current funnel root target for port 10000, `serve --bg --https=10000 --set-path=/study http://127.0.0.1:8350`, re-run `funnel --bg --https=10000 <root-target>`, verify with curl.
- `install-laptop.sh`: calls `install-blocker.sh`, sets up console venv + `launcher` into `~/.local/bin`, calls `install-widget.sh`.
- `launcher`: starts `studyforge_console` if not running, opens `chromium --app=http://127.0.0.1:8351 --start-fullscreen`, applies hyprland fullscreen rule best-effort.
- README: what it is, architecture diagram (ascii), install commands per device, env vars, safety behavior, whitelist tuning note.
- `.gitignore`: `.venv/`, `*.db`, `__pycache__/`, `.env`, `*.sqlite*`.

- [ ] Step 1: write scripts + README; `bash -n` all scripts. Step 2: run full test suites (hub, console, blocker render, widget render) → all PASS. Step 3: commit `feat(deploy): install scripts + readme`. Step 4: `gh repo create Nilabh-code/StudyForge --public`, push `main`.

## Self-review notes

- Spec coverage: hub API (T1–4), websites (T5), console+timer+tasks (T6–7), blocker incl. safety release (T8), widget both laptops (T9), mom funnel dashboard (T5+T10), second-laptop install (T10), outbox offline resilience (T6). Gap check: none.
- Type consistency: `create_app(db_path, token)` used by T1–T4 tests via conftest fixture; `Outbox.drain(send)->int`, `SessionController.start(task_id)` signatures match T6 tests; blocker verb set `apply|remove|status|print` matches T6 controller (`"apply"`/`"remove"`) and T8 test.
- Symbol audit: `now_ist` defined in T1 db.py, used T2/T3; `reap_interrupted` defined T2, called by session routes; `render` defined+tested in T9 only; conftest fixtures `client`/`db`/`token` declared in T1 (hub) and T6 (console) — each suite owns its own.