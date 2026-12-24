#!/usr/bin/env bash
# Install the StudyForge waybar widget on this machine. Idempotent.
# Usage: install-widget.sh <hub-base-url>   e.g. http://pi.tailcb8887.ts.net:8350
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HUB_URL="${1:?usage: install-widget.sh <hub-base-url>}"
REPO="$HERE/.."

command -v waybar >/dev/null 2>&1 || { echo "waybar not found — nothing to do"; exit 0; }

mkdir -p "$HOME/.local/bin" "$HOME/.config/waybar"
install -m755 "$HERE/studyforge-widget.py" "$HOME/.local/bin/studyforge-widget"

MODULE="$HOME/.config/waybar/studyforge.jsonc"
sed -e "s|__STUDYFORGE_HOME__|$HOME|" -e "s|__STUDYFORGE_PI__|$(echo "$HUB_URL" | sed -E 's|https?://||; s|:.*||')|" \
  "$HERE/studyforge.jsonc.template" > "$MODULE"
# the template's --url must be the full base url, fix it explicitly:
sed -i "s|--url http://[^ ]*|--url $HUB_URL|" "$MODULE"

# try to wire the module into the live waybar config
CFG="$HOME/.config/waybar/config.jsonc"
if [ -f "$CFG" ] && ! grep -q "studyforge" "$CFG"; then
  python3 - "$CFG" <<'PY'
import re, sys
path = sys.argv[1]
text = open(path).read()
for key in ("modules-right", "modules-left"):
    m = re.search(r'"%s"\s*:\s*\[' % key, text)
    if m:
        insert_at = m.end()
        text = text[:insert_at] + '\n    "custom/studyforge",' + text[insert_at:]
        open(path, "w").write(text)
        print(f"patched {key}")
        sys.exit(0)
print("NOT PATCHED")
sys.exit(1)
PY
  pkill -SIGUSR2 waybar 2>/dev/null || pkill waybar 2>/dev/null || true
  echo "widget wired into waybar"
else
  echo "add this to your waybar config manually:"
  echo "  \"custom/studyforge\": { \"exec\": \"$HOME/.local/bin/studyforge-widget --url $HUB_URL\" }"
fi

echo "== widget installed =="