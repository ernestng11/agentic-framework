"""Integration tests for scripts/pull_luma_events.fetch_events.

Runs fetch_events against a real local aiohttp server serving canned
list-events responses, exercising the actual HTTP + pagination path end to
end (no mocks). Needs no live Luma key.
"""

import os
import sys

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from pull_luma_events import fetch_events  # noqa: E402


def _make_server(handler):
    app = web.Application()
    app.router.add_get("/v1/calendar/list-events", handler)
    return TestServer(app)


def _two_page_handler(received):
    """Handler returning a 2-page event list; records each request."""
    pages = {
        None: {
            "entries": [{"api_id": "evt-1"}, {"api_id": "evt-2"}],
            "has_more": True,
            "next_cursor": "cursor-2",
        },
        "cursor-2": {
            "entries": [{"api_id": "evt-3"}],
            "has_more": False,
            "next_cursor": None,
        },
    }

    async def handler(request):
        received.append(dict(request.headers))
        return web.json_response(pages[request.query.get("pagination_cursor")])

    return handler


@pytest.mark.asyncio
async def test_paginates_and_aggregates():
    received = []
    server = _make_server(_two_page_handler(received))
    async with server:
        events = await fetch_events("test-key", base_url=str(server.make_url("")))
    assert [e["api_id"] for e in events] == ["evt-1", "evt-2", "evt-3"]
    # Two requests: page 1, then follow next_cursor to page 2.
    assert len(received) == 2


@pytest.mark.asyncio
async def test_sends_api_key_header():
    received = []
    server = _make_server(_two_page_handler(received))
    async with server:
        await fetch_events("secret-abc", base_url=str(server.make_url("")))
    assert received[0]["x-luma-api-key"] == "secret-abc"


@pytest.mark.asyncio
async def test_limit_truncates():
    received = []
    server = _make_server(_two_page_handler(received))
    async with server:
        events = await fetch_events(
            "test-key", limit=2, base_url=str(server.make_url(""))
        )
    assert len(events) == 2


@pytest.mark.asyncio
async def test_non_200_raises():
    async def boom(request):
        return web.json_response({"error": "nope"}, status=403)

    server = _make_server(boom)
    async with server:
        with pytest.raises(RuntimeError, match="403"):
            await fetch_events("test-key", base_url=str(server.make_url("")))
