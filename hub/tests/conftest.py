"""Shared fixtures: app client over a temp db, raw db handle, auth header."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from studyforge_hub import db
from studyforge_hub.app import create_app

TOKEN = "test-" + "hubkey123"


@pytest.fixture()
def db_file(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture()
def client(db_file):
    app = create_app(db_file, TOKEN)
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def raw_db(db_file):
    conn = db.connect(db_file)
    yield conn
    conn.close()


@pytest.fixture()
def auth():
    return {"Authorization": f"Bearer {TOKEN}"}