"""Blocker render tests: ruleset + dnsmasq allowlist contents (no root needed)."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SH = ROOT / "blocker" / "studyforge-blocker.sh"
CONF = ROOT / "blocker" / "studyforge-dnsmasq.conf"

WHITELIST = [
    "youtube.com",
    "ytimg.com",
    "googlevideo.com",
    "pw.live",
    "chatgpt.com",
    "openai.com",
    "oaiusercontent.com",
    "qwen.ai",
]


def test_print_contains_core_rules():
    out = subprocess.run(
        ["bash", str(SH), "print"], capture_output=True, text=True, check=True
    ).stdout
    for needle in [
        "table inet studyforge",
        "ct state established,related accept",
        'oifname "lo" accept',
        "192.168.0.0/16",
        "100.64.0.0/10",
        "127.0.0.1",
        "udp dport 53 drop",
        "drop",
    ]:
        assert needle in out, needle


def test_whitelist_in_dnsmasq_conf():
    text = CONF.read_text()
    for d in WHITELIST:
        assert f"server=/{d}/1.1.1.1" in text, d
    assert "address=/#/" in text
    assert "listen-address=127.0.0.1" in text


def test_unknown_verb_exits_2():
    r = subprocess.run(["bash", str(SH), "bogus"], capture_output=True, text=True)
    assert r.returncode == 2