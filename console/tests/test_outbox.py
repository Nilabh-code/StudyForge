"""Outbox: ordering, success-only removal, stop-on-failure."""
from __future__ import annotations

from studyforge_console.hubsync import Outbox


def test_add_and_pending(tmp_path):
    ob = Outbox(str(tmp_path / "o.db"))
    assert ob.pending() == 0
    ob.add("session_record", {"device": "x", "started_at": "a", "ended_at": "b"})
    assert ob.pending() == 1


def test_drain_sends_in_order_and_clears(tmp_path):
    ob = Outbox(str(tmp_path / "o.db"))
    ob.add("e1", {"n": 1})
    ob.add("e2", {"n": 2})
    sent = []

    def send_ok(t, p):
        sent.append((t, p))
        return True

    assert ob.drain(send_ok) == 2
    assert ob.pending() == 0
    assert [s[0] for s in sent] == ["e1", "e2"]
    assert sent[0][1] == {"n": 1}
    assert sent[1][1] == {"n": 2}


def test_drain_stops_on_failure_keeps_order(tmp_path):
    ob = Outbox(str(tmp_path / "o.db"))
    ob.add("e1", {"n": 1})
    ob.add("e2", {"n": 2})
    seen = []

    def send_fail(t, p):
        seen.append(t)
        return False

    assert ob.drain(send_fail) == 0
    assert seen == ["e1"]
    assert ob.pending() == 2

    def send_ok(t, p):
        return True

    assert ob.drain(send_ok) == 2
    assert ob.pending() == 0


def test_partial_drain(tmp_path):
    ob = Outbox(str(tmp_path / "o.db"))
    ob.add("e1", {"n": 1})
    ob.add("e2", {"n": 2})
    ob.add("e3", {"n": 3})
    attempts = []

    def send_second_fails(t, p):
        attempts.append(t)
        return t != "e2"

    assert ob.drain(send_second_fails) == 1
    assert ob.pending() == 2