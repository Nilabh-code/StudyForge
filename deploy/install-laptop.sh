#!/usr/bin/env bash
# Full StudyForge install on the study laptop (2nd laptop).
# Usage: STUDYFORGE_HUB_URL=http://<pi>:8350 bash deploy/install-laptop.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HUB_URL="${STUDYFORGE_HUB_URL:?set STUDYFORGE_HUB_URL, e.g. http://pi.tailcb8887.ts.net:8350}"

echo "== StudyForge laptop install =="

# 1. blocker (dnsmasq + nft + polkit + safety timer)
bash "$HERE/blocker/install-blocker.sh"

# 2. console app
if [ ! -x console/.venv/bin/python ]; then
  uv venv console/.venv --python 3.13
fi
uv pip install -q -e console --python console/.venv/bin/python

# 3. launcher (hub url + optional device token baked in)
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/studyforge-console" <<EOF
#!/usr/bin/env bash
set -euo pipefail
URL="http://127.0.0.1:8351"
if ! curl -sf "\$URL/api/state" >/dev/null 2>&1; then
  cd "$HERE"
  STUDYFORGE_HUB_URL="$HUB_URL" STUDYFORGE_TOKEN="${STUDYFORGE_TOKEN:-}" \
    nohup console/.venv/bin/python -m studyforge_console \
    >"\$HOME/.local/state/studyforge/console.log" 2>&1 &
  for _ in \$(seq 1 20); do
    curl -sf "\$URL/api/state" >/dev/null 2>&1 && break
    sleep 0.5
  done
fi
chromium --app="\$URL" --start-fullscreen --window-size=1600,900 &
sleep 1
hyprctl keyword windowrulev2 "fullscreen, title:^(StudyForge)\$" >/dev/null 2>&1 || true
EOF
chmod +x "$HOME/.local/bin/studyforge-console"
if [ -z "${STUDYFORGE_TOKEN:-}" ]; then
  echo "WARN: no STUDYFORGE_TOKEN given — sessions will not register on the hub."
  echo "      copy the token from the pi (~/.config/studyforge/env) and re-run with"
  echo "      export it as the token env var, and re-run install-laptop.sh"
fi

# 4. widget
bash "$HERE/widget/install-widget.sh" "$HUB_URL"

echo "== laptop installed =="
echo "start studying with: studyforge-console"