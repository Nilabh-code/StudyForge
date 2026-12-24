#!/usr/bin/env bash
# Install the StudyForge blocker on a laptop. Idempotent; run as normal user.
# Root steps go through pkexec (needs the polkit rule installed first run).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USER_NAME="$(id -un)"
HELPER="/usr/libexec/studyforge-blocker"

# root escalation: pkexec when it works without prompting (desktop session),
# otherwise sudo (headless/SSH; sudo -A uses SUDO_ASKPASS when set)
if timeout 5 pkexec /usr/bin/true >/dev/null 2>&1; then
  ROOT="pkexec"
elif [ -n "${SUDO_ASKPASS:-}" ]; then
  ROOT="sudo -A"
else
  ROOT="sudo"
fi
echo "-- using $ROOT for root steps"

echo "== StudyForge blocker install =="

# 1. packages (one-time)
if ! command -v dnsmasq >/dev/null 2>&1 || ! command -v nft >/dev/null 2>&1; then
  echo "-- installing dnsmasq + nftables"
  $ROOT pacman -S --needed --noconfirm dnsmasq nftables
fi

# 2. root helper + state dir
$ROOT install -Dm755 "$HERE/studyforge-blocker.sh" "$HELPER"
$ROOT mkdir -p /var/lib/studyforge

# 3. polkit rule: passwordless pkexec of exactly this helper
RULES="/etc/polkit-1/rules.d/90-studyforge.rules"
sed "s/__STUDYFORGE_USER__/$USER_NAME/" "$HERE/90-studyforge.rules.template" |
  $ROOT install -Dm644 /dev/stdin "$RULES"

# 4. dnsmasq allowlist instance
$ROOT install -Dm644 "$HERE/studyforge-dnsmasq.conf" /etc/dnsmasq-studyforge.conf
$ROOT install -Dm644 "$HERE/dnsmasq-studyforge.service" \
  /etc/systemd/system/dnsmasq-studyforge.service
$ROOT systemctl daemon-reload
$ROOT systemctl enable --now dnsmasq-studyforge.service

# 5. user-side safety timer
mkdir -p "$HOME/.local/bin" "$HOME/.config/systemd/user"
install -m755 "$HERE/studyforge-safety.sh" "$HOME/.local/bin/studyforge-safety"
install -m644 "$HERE/studyforge-safety.service" \
  "$HOME/.config/systemd/user/studyforge-safety.service"
install -m644 "$HERE/studyforge-safety.timer" \
  "$HOME/.config/systemd/user/studyforge-safety.timer"
systemctl --user daemon-reload
systemctl --user enable --now studyforge-safety.timer

# 6. verify pkexec is passwordless for our helper
if pkexec "$HELPER" status >/dev/null 2>&1; then
  echo "OK: pkexec runs the helper without a prompt"
else
  echo "WARN: pkexec wants a password — check $RULES and run 'pkaction' to confirm the action id"
fi

echo "== blocker installed =="