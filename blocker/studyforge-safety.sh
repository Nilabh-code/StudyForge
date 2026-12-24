#!/usr/bin/env bash
# StudyForge safety release: auto-unlock if the console dies or the max
# duration passes, so Nilabh is never locked out of his own laptop.
# Runs as the user from a 60s systemd timer.
set -euo pipefail

LOCK="/var/lib/studyforge/lock"
HB="$HOME/.local/state/studyforge/heartbeat"
MAX_SECONDS=14400   # 4 h hard cap
STALE_SECONDS=120   # heartbeat older than this -> console is gone
LOGDIR="$HOME/.local/state/studyforge"
LOG="$LOGDIR/safety.log"

log() { mkdir -p "$LOGDIR"; echo "$(date -Is) $1" >> "$LOG"; }

[ -f "$LOCK" ] || exit 0

now=$(date +%s)
applied=$(cat "$LOCK" 2>/dev/null || echo 0)
reason=""

if [ $((now - applied)) -gt "$MAX_SECONDS" ]; then
  reason="max duration exceeded"
elif [ -f "$HB" ]; then
  hb=$(stat -c %Y "$HB" 2>/dev/null || echo 0)
  if [ $((now - hb)) -gt "$STALE_SECONDS" ]; then
    reason="heartbeat stale"
  fi
elif [ $((now - applied)) -gt "$STALE_SECONDS" ]; then
  reason="no heartbeat file"
fi

if [ -n "$reason" ]; then
  log "releasing lockdown: $reason"
  pkexec /usr/libexec/studyforge-blocker remove || log "pkexec remove FAILED"
fi