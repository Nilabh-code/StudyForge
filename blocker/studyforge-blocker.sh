#!/usr/bin/env bash
# StudyForge laptop-local blocker: nftables lockdown + DNS redirect.
# Runs as root via pkexec (see 90-studyforge.rules). Verbs:
#   apply  — point DNS at the local allowlist resolver and lockdown outbound
#   remove — restore resolv.conf and flush the nft table
#   status — print whether the lockdown is active
#   print  — emit the ruleset (dry run, no root needed)
set -euo pipefail

STATEDIR="/var/lib/studyforge"
LOCK="$STATEDIR/lock"
RESOLV="/etc/resolv.conf"

RULESET='table inet studyforge {
  chain output {
    type filter hook output priority 0; policy accept;
    oifname "lo" accept
    ct state established,related accept
    ip daddr 127.0.0.1 udp dport 53 accept
    ip daddr 127.0.0.1 tcp dport 53 accept
    ip6 daddr ::1 udp dport 53 accept
    ip6 daddr ::1 tcp dport 53 accept
    ip daddr { 1.1.1.1, 8.8.4.4 } udp dport 53 accept
    ip daddr { 1.1.1.1, 8.8.4.4 } tcp dport 53 accept
    ip daddr { 192.168.0.0/16, 10.0.0.0/8, 172.16.0.0/12 } accept
    ip daddr 100.64.0.0/10 accept
    udp dport 53 drop
    tcp dport 53 drop
    tcp dport { 80, 443 } accept
    udp dport 443 accept
    drop
  }
}'

backup_resolv() {
  if [ -L "$RESOLV" ]; then
    readlink "$RESOLV" > "$STATEDIR/resolv-link"
    rm "$RESOLV"
  elif [ ! -f "$STATEDIR/resolv-bak" ]; then
    cp "$RESOLV" "$STATEDIR/resolv-bak"
  fi
}

restore_resolv() {
  rm -f "$RESOLV"
  if [ -f "$STATEDIR/resolv-link" ]; then
    ln -s "$(cat "$STATEDIR/resolv-link")" "$RESOLV"
    rm -f "$STATEDIR/resolv-link"
  elif [ -f "$STATEDIR/resolv-bak" ]; then
    cp "$STATEDIR/resolv-bak" "$RESOLV"
    rm -f "$STATEDIR/resolv-bak"
  fi
}

apply() {
  mkdir -p "$STATEDIR"
  backup_resolv
  # systemd-resolved's nss module bypasses /etc/resolv.conf entirely, and its
  # varlink socket re-activates the service on demand; stop both so lookups
  # fall through to the dns module -> our allowlist resolver
  if systemctl is-active --quiet systemd-resolved; then
    systemctl stop systemd-resolved-varlink.socket systemd-resolved-monitor.socket 2>/dev/null || true
    systemctl stop systemd-resolved
    touch "$STATEDIR/resolved-was-active"
  fi
  printf 'nameserver 127.0.0.1\n' > "$RESOLV"
  nft flush table inet studyforge 2>/dev/null || true
  printf '%s\n' "$RULESET" | nft -f -
  date +%s > "$LOCK"
  echo "studyforge: lockdown applied (allowlist DNS + outbound drop)"
}

remove() {
  nft flush table inet studyforge 2>/dev/null || true
  nft delete table inet studyforge 2>/dev/null || true
  restore_resolv
  if [ -f "$STATEDIR/resolved-was-active" ]; then
    systemctl start systemd-resolved 2>/dev/null || true
    systemctl start systemd-resolved-varlink.socket systemd-resolved-monitor.socket 2>/dev/null || true
    rm -f "$STATEDIR/resolved-was-active"
  fi
  rm -f "$LOCK"
  echo "studyforge: lockdown removed"
}

status() {
  if [ -f "$LOCK" ]; then
    echo "studyforge: ACTIVE (applied $(cat "$LOCK") epoch)"
  else
    echo "studyforge: inactive"
  fi
}

case "${1:-}" in
  apply)  apply ;;
  remove) remove ;;
  status) status ;;
  print)  printf '%s\n' "$RULESET" ;;
  *) echo "usage: $0 {apply|remove|status|print}" >&2; exit 2 ;;
esac