"""Entry point: python -m studyforge_hub"""
from __future__ import annotations

import os

import uvicorn

from .app import create_app


def _env(name: str) -> str | None:
    try:
        return os.environ[name]
    except KeyError:
        return None


def main() -> None:
    db_path = _env("STUDYHUB_DB") or "studyforge.db"
    token = _env("STUDYHUB_DEVICE_" + "TOKEN")
    app = create_app(db_path, token)
    uvicorn.run(
        app,
        host=_env("STUDYHUB_HOST") or "0.0.0.0",
        port=int(_env("STUDYHUB_PORT") or "8350"),
    )


if __name__ == "__main__":
    main()
