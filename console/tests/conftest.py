"""Shared fixtures for console tests: fake hub transport, blocker recorder."""
from __future__ import annotations

import httpx
import pytest


class FakeHub:
    """Records calls; configurable responses per path."""

    def __init__(self):
        self.calls = []
        self.responses = {}
        self.fail = False

    def transport(self) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            self.calls.append((request.method, request.url.path))
            if self.fail:
                raise httpx.ConnectError("hub down")
            key = request.url.path
            status, body = self.responses.get(key, (200, {}))
            return httpx.Response(status, json=body)

        return httpx.MockTransport(handler)


@pytest.fixture()
def hub():
    return FakeHub()