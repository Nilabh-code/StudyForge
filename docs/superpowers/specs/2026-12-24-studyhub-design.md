# StudyHub — design spec

Date: 2026-12-24
Status: draft for Nilabh's review
Owner: Nilabh

## Goal

A study-discipline system for Nilabh:

- A **study console** on the 2nd laptop (Omarchy): start a study session, see
  what to study and for how long, work behind an elegant fullscreen timer.
- A **laptop-local blocker**: while study mode is on, only whitelisted sites
  (YouTube Music, YouTube, pw.live, ChatGPT, Qwen) are reachable from that
  laptop. Nothing else on the network is affected.
- A **Pi hub** holding tasks, study sessions, and notes.
- A **website** on the Pi: Nilabh manages tasks and notes wrong/difficult
  questions; his mom sees a read-only progress dashboard (tasks done per day,
  total study time, bar charts) on a public Tailscale funnel URL.
- A **top-bar widget** on BOTH laptops (waybar): time studied today, and the
  next study session — countdown + how long it runs.

## Devices and roles

| Device | Role |
|---|---|
| 2nd laptop (Omarchy, being set up) | study machine: console + blocker + widget |
| Current PC (Omarchy MSI laptop) | widget only |
| Raspberry Pi 5 | hub: API + website + data |
| Mom's phone | reads the public dashboard via funnel |

All times stored and displayed in IST.

## Components

### 1. Hub — Raspberry Pi

- Python FastAPI + SQLite (stdlib `sqlite3`), single small package under
  `hub/`. Runs as a systemd **user** unit (`studyhub.service`,
  `Restart=always`, linger on) bound to `0.0.0.0:8350` (verify free at
  deploy).
- Serves both the REST API and the website.

**Auth model**

- Laptop clients and the console present a per-device bearer token
  (`STUDYHUB_DEVICE_TOKEN`, stored 0600 in `.env` on each laptop).
- Mom's dashboard is read-only stats only: no login, protected by the
  unguessable funnel path. No writes are possible without a token.

**Data model**

- `tasks(id, title, subject, planned_start, planned_minutes, status,
  created_at, done_at)` — status: `open | done | skipped`.
- `sessions(id, started_at, ended_at, device, task_id NULL,
  status)` — status: `active | ended | interrupted`.
- `notes(id, kind, subject, content, created_at)` — kind: `wrong |
  difficult`.
- Daily aggregates are computed on read, not stored.

**REST API** (all under `/api/`, device-token except where noted)

- `GET /api/tasks?date=YYYY-MM-DD` — tasks for a day.
- `POST /api/tasks`, `PATCH /api/tasks/<id>` — create / mark done-skip.
- `POST /api/sessions/start` → session id; starts server-side clock.
- `POST /api/sessions/<id>/heartbeat` — every 30 s from the console; keeps
  the session alive.
- `POST /api/sessions/<id>/end` — stop; writes ended_at.
- `GET /api/sessions?date=` — session history.
- `GET/POST /api/notes`.
- `GET /api/widget` — **no auth**: `{studied_minutes_today, next_task:
  {title, starts_in_minutes, planned_minutes} | null, active_session: bool}`.
  Polled by both laptops' waybar widgets every 15 s.
- `GET /api/stats/daily?from=&to=` — per-day tasks-done and minutes-studied
  series for the dashboard.

**Crash handling**: a session whose heartbeat is older than 90 s is closed
as `interrupted` with `ended_at = last heartbeat` (time counted, flagged).

### 2. Study console — 2nd laptop

- Local web app (FastAPI, uv venv) on `127.0.0.1:8351`, opened fullscreen by
  a launcher (`studyhub-console`): Chromium `--app=http://127.0.0.1:8351`
  fullscreen, pinned via a hyprland window rule.
- UI, PAPER palette (cream `#FAF3E7` halftone background, ink `#141414`
  borders, hard offset shadows, forge-orange `#F0561D` accent):
  - Today's tasks: what to study, planned start, planned minutes, status.
  - Pick a task → big elegant session timer (count-up, huge type) with
    start/pause/stop. Starting a session also arms the blocker.
  - Session log for today.
- Talks to the hub: fetch tasks, start/heartbeat/end sessions. If the hub is
  unreachable, events are spooled to a local SQLite outbox and synced when
  the hub returns (blocker is local and keeps working regardless).

### 3. Blocker — 2nd laptop, laptop-local only

Two cooperating pieces; root is needed once, then only via a narrow
sudoers NOPASSWD grant.

**a. DNS allowlist (dnsmasq, always running on 127.0.0.1:53)**

- Resolves ONLY whitelisted domains (and their subdomains); everything else
  gets NXDOMAIN. Upstream: 1.1.1.1.
- Whitelist v1: `youtube.com`, `ytimg.com`, `googlevideo.com`, `pw.live`,
  `chatgpt.com`, `openai.com`, `oaiusercontent.com`, `qwen.ai`.
  CDN gaps found in testing are added explicitly during implementation
  (never whole-CDN wildcards unless required).
- Outside study mode dnsmasq is harmless: the system resolver is used
  normally.

**b. nftables lockdown (applied only while study mode is on)**

- Allow: loopback, established/related, LAN (192.168.0.0/16) + tailnet
  (100.64.0.0/10), DNS to 127.0.0.1 (the allowlist resolver) and to its
  upstreams (1.1.1.1/8.8.4.4), and web ports 80/443/tcp + 443/udp.
- Block: every other outbound flow, including direct port-53 egress (no
  rogue DNS) — non-whitelisted domains never resolve, so they cannot be
  reached. Residual bypass: raw IP literals instead of domains (accepted
  for v1; needs deliberate IP entry, not a click).
- Implemented as a script `/usr/libexec/studyforge-blocker` (apply/remove),
  run via `sudo -n` under a sudoers grant (NOPASSWD) limited to exactly
  `apply`/`remove`/`status` of that script. (Design changed from polkit/pkexec
  during implementation: polkit subject semantics over headless sessions were
  unreliable; sudoers is deterministic and visudo-verifiable.)
- The console arms the blocker when a session starts and disarms it on stop.
- **Safety release**: the lockdown carries a max-duration guard (default 4
  h) and a heartbeat file written by the console; a user-level timer runs a
  checker that removes the rules automatically if the heartbeat goes stale
  or the max duration passes, so Nilabh is never locked out.

### 4. Widget — both laptops

- A waybar **custom module** (shell/python script + waybar config snippet),
  polling `GET /api/widget` every 15 s.
- Shows: minutes studied today, and when a task is scheduled: next session
  name, `starts in Xm`, `runs Xm`. While a session is active it shows the
  live session instead of the countdown.
- Install = drop the script + a waybar config include on each laptop.

### 5. Website — served by the hub

- **Mom view** (public via funnel): per-day bar charts — tasks completed and
  minutes studied — rendered as plain CSS/SVG bars in the PAPER style (no
  heavy JS deps), current streak, today's numbers. Read-only.
- **Nilabh view** (token login): task CRUD with planned start/duration,
  notes (wrong/difficult questions, tagged by subject), session history.

## Deployment

**Pi**

1. Clone repo, uv venv, systemd user unit, funnel path.
2. Tailscale: add `/study` handler on the existing funnel port 10000.
   Known procedure (from questboard/agrobot): back up `serve status
   --json`, add the path handler with `--set-path`, then RE-RUN
   `tailscale funnel --bg --https=10000 <root>` because adding a handler
   strips funnel for that port. Verify the public URL works with
   `curl --resolve`.

**2nd laptop (when Omarchy install is ready)**

- `install.sh`: uv venv, `pkexec pacman -S dnsmasq nftables` (one-time),
  dnsmasq allowlist config, `/usr/libexec/studyhub-blocker` + polkit rule,
  console app + launcher + hyprland window rule, waybar widget, autostart of
  the hub-sync daemon. Idempotent; safe to re-run.

**Current PC**: widget only (`install-widget.sh`).

## Failure handling summary

- Hub down → console spools events locally, blocker unaffected, widget shows
  last-known data.
- Console crash mid-session → hub closes it `interrupted` after 90 s;
  blocker guard releases the lockdown.
- Pi reboot → systemd user unit restarts it; funnel survives (serve is
  `--bg`).

## Testing

- pytest (venv): hub API incl. auth, session heartbeat/interrupt logic,
  daily aggregation, widget endpoint shape, note CRUD.
- Blocker: config-generation dry runs (dnsmasq conf + nft ruleset rendered
  from the same constants); no live nft in CI.
- Manual checklist on the laptop: whitelist sites work during study mode,
  a blocked site fails, safety release fires when the console is killed,
  widget countdown matches a scheduled task.

## Out of scope (v1)

- Phone app / mobile client.
- Multi-user (dad, friends) — stats are Nilabh-only data.
- Automatic task importing (timetable files, pw.live sync).
- Blocking desktop apps by process name (network allowlist covers all five
  allowed tools, which are web apps; local offline apps are not targeted).

## Milestones (for the implementation plan)

1. Hub: data model + API + tests.
2. Website: mom dashboard + Nilabh manage view.
3. Console app: tasks view, timer, hub sync, outbox.
4. Blocker: dnsmasq + nft helper + polkit + safety release.
5. Widget script + waybar module.
6. Deploy to Pi + funnel path; widget install on current PC.
7. 2nd laptop install once his Omarchy setup is ready.