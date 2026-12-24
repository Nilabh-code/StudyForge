"""Session controller: blocker arming, heartbeat file, offline spooling, sync."""
from __future__ import annotations

from pathlib import Path

from studyforge_console.controller import SessionController


def _fake_blocker(tmp_path: Path, log: Path) -> str:
    b = tmp_path / "blk"
    b.write_text(f'#!/bin/sh\necho "$@" >> {log}\n')
    b.chmod(0o755)
    return str(b)


def test_start_arms_blocker_and_writes_heartbeat(tmp_path, hub):
    log = tmp_path / "blocker.log"
    blocker = _fake_blocker(tmp_path, log)
    hub.responses["/api/sessions/start"] = (201, {"id": 7})
    hb = tmp_path / "hb"
    c = SessionController(
        "http://hub.test", "tok", blocker_cmd=blocker,
        heartbeat_path=str(hb), outbox_path=str(tmp_path / "ob.db"),
        transport=hub.transport(),
    )
    c.use_sudo = False
    r = c.start()
    assert r["ok"] is True
    assert r["offline"] is False
    assert ("POST", "/api/sessions/start") in hub.calls
    assert log.read_text().strip() == "apply"
    assert hb.exists()
    assert c.state()["active"] is True


def test_stop_disarms_blocker_and_ends_session(tmp_path, hub):
    log = tmp_path / "blocker.log"
    blocker = _fake_blocker(tmp_path, log)
    hub.responses["/api/sessions/start"] = (201, {"id": 7})
    hub.responses["/api/sessions/7/end"] = (200, {"ok": True})
    c = SessionController(
        "http://hub.test", "tok", blocker_cmd=blocker,
        outbox_path=str(tmp_path / "ob.db"), transport=hub.transport(),
    )
    c.use_sudo = False
    c.start()
    r = c.stop()
    assert r["ok"] is True
    assert ("POST", "/api/sessions/7/end") in hub.calls
    verbs = log.read_text().split()
    assert verbs == ["apply", "remove"]
    assert c.state()["active"] is False


def test_no_blocker_cmd_is_noop(tmp_path, hub):
    hub.responses["/api/sessions/start"] = (201, {"id": 1})
    c = SessionController(
        "http://hub.test", "tok", blocker_cmd="/nonexistent/blocker",
        outbox_path=str(tmp_path / "ob.db"), transport=hub.transport(),
    )
    assert c.start()["ok"] is True
    assert c.stop()["ok"] is True


def test_hub_refusal_surfaces_error_and_does_not_arm(tmp_path, hub):
    log = tmp_path / "blocker.log"
    blocker = _fake_blocker(tmp_path, log)
    hub.responses["/api/sessions/start"] = (
        409, {"detail": "a session is already active for this device"},
    )
    c = SessionController(
        "http://hub.test", "tok", blocker_cmd=blocker,
        outbox_path=str(tmp_path / "ob.db"), transport=hub.transport(),
    )
    c.use_sudo = False
    r = c.start()
    assert r["ok"] is False
    assert "409" in r["error"]
    assert "already active" in r["error"]
    # lockdown must NOT be armed for a session the hub never created
    assert not log.exists()
    assert c.state()["active"] is False


def test_offline_start_spools_record_on_stop(tmp_path, hub):
    hub.fail = True
    c = SessionController(
        "http://hub.test", "tok", outbox_path=str(tmp_path / "ob.db"),
        transport=hub.transport(),
    )
    r = c.start()
    assert r["ok"] is True
    assert r["offline"] is True
    assert c.outbox.pending() == 0  # nothing spooled yet — spool happens at stop
    c.stop()
    assert c.outbox.pending() == 1


def test_sync_once_sends_offline_record(tmp_path, hub):
    hub.fail = True
    c = SessionController(
        "http://hub.test", "tok", outbox_path=str(tmp_path / "ob.db"),
        transport=hub.transport(),
    )
    c.start()
    c.stop()
    hub.fail = False
    hub.responses["/api/sessions/record"] = (201, {"id": 9})
    assert c.sync_once() == 1
    assert any(p == "/api/sessions/record" for _, p in hub.calls)
    assert c.outbox.pending() == 0


def test_double_start_rejected(tmp_path, hub):
    hub.responses["/api/sessions/start"] = (201, {"id": 3})
    c = SessionController(
        "http://hub.test", "t", outbox_path=str(tmp_path / "ob.db"),
        transport=hub.transport(),
    )
    assert c.start()["ok"] is True
    assert c.start()["ok"] is False
    c.stop()