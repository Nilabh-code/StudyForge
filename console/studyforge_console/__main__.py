"""Entry point: python -m studyforge_console"""
from __future__ import annotations

from .app import create_console


def main() -> None:
    import os

    import uvicorn

    app = create_console()
    port = int(os.environ["STUDYFORGE_CONSOLE_PORT"] if "STUDYFORGE_CONSOLE_PORT" in os.environ else "8351")
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
