# StudyForge

A study-discipline system for Nilabh: a laptop-local study console with an
elegant timer and a distraction blocker, a Raspberry Pi hub that tracks
tasks / study time / notes, a public progress dashboard for his mom, and a
bar widget on every laptop (Omarchy shell plugin — click the student icon
for the progress + ETA popup).

```
┌─────────────────────┐         ┌──────────────────────────────┐
│ 2nd laptop (Omarchy)│         │        Raspberry Pi 5        │
│  study console UI   │◄───────►│  studyforge hub (FastAPI +   │
│  nftables + dnsmasq │  HTTP   │  SQLite, :8350)              │
│  blocker (study     │         │  website: / (mom dashboard)  │
│  mode only)         │         │           /manage (tasks +   │
│  bar plugin         │         │           notes)             │
├─────────────────────┤         │  public via tailscale funnel │
│ current PC          │         │  :10000/study/               │
│  bar plugin         │◄───────►│                              │
└─────────────────────┘         └──────────────────────────────┘
```

## Pieces

| Path | What |
|---|---|
| `hub/` | FastAPI + SQLite hub: tasks, sessions, notes, widget/stats endpoints, website. Runs on the Pi. |
| `console/` | Local study screen on the 2nd laptop: task list, big timer, hub sync with offline outbox. |
| `blocker/` | Laptop-local lockdown: dnsmasq domain allowlist + nftables output rules, applied only during study mode, with a safety auto-release. |
| `widget/omarchy-plugin/` | Omarchy shell bar plugin (QML): student glyph on the bar, click → rugged popup with today's progress bar, session/next-task ETA and the task list. Polls the hub's public `/api/widget`. |
| `deploy/` | Install scripts for the Pi and the laptop. |

## How study mode works

1. `studyforge-console` opens the fullscreen study screen.
2. Picking a task and pressing **START** creates a session on the hub, arms
   the blocker, and starts the heartbeat.
3. The blocker (on that laptop only):
   - points DNS at a local dnsmasq that resolves **only** whitelisted
     domains (youtube.com, ytimg.com, googlevideo.com, pw.live,
     chatgpt.com, openai.com, oaiusercontent.com, qwen.ai) — everything
     else is NXDOMAIN;
   - installs nftables rules allowing only loopback, established flows,
     LAN/tailnet and local DNS — all other outbound is dropped.
4. **STOP** removes the rules. If the console dies, a 60 s user timer
   auto-releases the lockdown (stale heartbeat or 4 h max) — you are never
   locked out.

The whitelist lives in `blocker/studyforge-dnsmasq.conf`; add domains there
when testing reveals CDN gaps.

## Install

**Pi (hub):**
```bash
git clone https://github.com/Nilabh-code/StudyForge && cd StudyForge
bash deploy/install-pi.sh
```
Then the dashboard is at `https://<pi-tailnet>:10000/study/` and the manage
view at `/study/manage` (token in `~/.config/studyforge/env` on the Pi).

**2nd laptop (console + blocker + bar plugin):**
```bash
STUDYFORGE_HUB_URL=http://<pi-tailnet>:8350 bash deploy/install-laptop.sh
studyforge-console   # starts studying
```

**Any Omarchy laptop (bar plugin only):**
```bash
cp -r widget/omarchy-plugin ~/.config/omarchy/plugins/nilabh.studyforge
omarchy bar put nilabh.studyforge --section left
# edit hubUrl in BarWidget.qml if the pi address differs
```

## Tests

```bash
cd hub    && uv venv .venv --python 3.13 && uv pip install -e ".[dev]" --python .venv/bin/python && .venv/bin/python -m pytest tests -q
cd console && (same) && .venv/bin/python -m pytest tests -q
.venv/bin/python -m pytest blocker/tests -q   # from repo root, any venv with pytest
```

## Env vars

| Var | Where | Meaning |
|---|---|---|
| `STUDYHUB_DB` | hub | sqlite path (default `./studyforge.db`) |
| `STUDYHUB_DEVICE_TOKEN` | hub | bearer token; unset = all token routes 503 |
| `STUDYFORGE_HUB_URL` | console | hub base url |
| `STUDYFORGE_TOKEN` | console | same bearer token |

Spec: `docs/superpowers/specs/2026-12-24-studyhub-design.md`
Plan: `docs/superpowers/plans/2026-12-24-studyforge-implementation.md`