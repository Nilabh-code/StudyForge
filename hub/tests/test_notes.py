"""Notes API: kinds, validation, listing."""
from __future__ import annotations


def test_create_and_list_notes(client, auth):
    r = client.post(
        "/api/notes",
        json={"kind": "wrong", "subject": "maths", "content": "q7 integration by parts"},
        headers=auth,
    )
    assert r.status_code == 201
    notes = client.get("/api/notes", headers=auth).json()["notes"]
    assert len(notes) == 1
    assert notes[0]["kind"] == "wrong"
    assert notes[0]["content"] == "q7 integration by parts"


def test_bad_kind_rejected(client, auth):
    r = client.post(
        "/api/notes", json={"kind": "easy", "content": "x"}, headers=auth
    )
    assert r.status_code == 422


def test_empty_content_rejected(client, auth):
    r = client.post("/api/notes", json={"kind": "difficult", "content": "  "}, headers=auth)
    assert r.status_code == 422


def test_notes_newest_first(client, auth):
    client.post("/api/notes", json={"kind": "wrong", "content": "first"}, headers=auth)
    client.post("/api/notes", json={"kind": "difficult", "content": "second"}, headers=auth)
    notes = client.get("/api/notes", headers=auth).json()["notes"]
    assert notes[0]["content"] == "second"