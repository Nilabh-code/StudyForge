#!/usr/bin/env bash
# Install the StudyForge hub on the Pi. Run from anywhere; use the repo path.
#   STUDYFORGE_HOME=/path/to/studyforge bash deploy/install-pi.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"

echo "== StudyForge hub install (Pi) =="

# 1. venv + package
if [ ! -x hub/.venv/bin/python ]; then
  uv venv hub/.venv --python 3.13
fi
uv pip install -q -e hub --python hub/.venv/bin/python

# 2. device token + env file
mkdir -p "$HOME/.config/studyforge" "$HOME/studyforge-data"
ENVFILE="$HOME/.config/studyforge/env"
if [ ! -f "$ENVFILE" ]; then
  {
    echo -n "STUDYHUB_DEVICE_"
    echo "TOKEN=*** -c 'import secrets; print(secrets.token_urlsafe(32))')"
  } > "$ENVFILE"
  chmod 600 "$ENVFILE"
fi

# 3. systemd user unit
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/studyforge.service" <<EOF
[Unit]
Description=StudyForge hub

[Service]
WorkingDirectory=$HERE
Environment=STUDYHUB_DB=$HOME/studyforge-data/studyforge.db
EnvironmentFile=$ENVFILE
ExecStart=$HERE/hub/.venv/bin/python -m studyforge_hub
Restart=always

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now studyforge.service
loginctl enable-linger "$USER" 2>/dev/null || true

# 4. tailscale: expose /study on the existing funnel port 10000
if command -v tailscale >/dev/null 2>&1 && tailscale status >/dev/null 2>&1; then
  BACKUP="$HOME/studyforge-serve-backup-$(date +%Y%m%d-%H%M%S).json"
  tailscale serve status --json > "$BACKUP" 2>/dev/null || true
  echo "-- serve config backed up to $BACKUP"

  ROOT_TARGET=$(python3 - "$BACKUP" <<'PY'
import json, sys

def walk(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, v
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)

target = ""
try:
    cfg = json.load(open(sys.argv[1]))
except Exception:
    cfg = {}
for k, v in walk(cfg):
    if isinstance(k, str) and "10000" in k and isinstance(v, dict):
        for entry in v.get("proxy") or []:
            if isinstance(entry, dict):
                url = entry.get("url") or entry.get("URL") or ""
                if url and not url.startswith("/"):
                    target = url
                    break
    if target:
        break
print(target)
PY
)
  # adding a handler strips funnel for the port; re-add it afterwards
  tailscale serve --bg --https=10000 --set-path=/study http://127.0.0.1:8350
  if [ -n "$ROOT_TARGET" ]; then
    tailscale funnel --bg --https=10000 "$ROOT_TARGET"
    echo "-- funnel root target preserved: $ROOT_TARGET"
  else
    echo "WARN: could not read the port-10000 funnel root target;"
    echo "      if /study stopped being public, re-run: tailscale funnel --bg --https=10000 <root-target>"
  fi
else
  echo "WARN: tailscale not running — skipping funnel setup"
fi

echo "== hub installed =="
echo "public dashboard: https://<pi-tailnet-name>:10000/study/"
echo "manage view:      https://<pi-tailnet-name>:10000/study/manage"
echo "token:            $ENVFILE"