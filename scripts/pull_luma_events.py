#!/usr/bin/env python3
"""Pull events from Luma (lu.ma) and write them to a JSON file.

Uses Luma's public REST API (GET /v1/calendar/list-events), auto-paginating
through every event the calendar's API key manages. Requires a Luma Plus
calendar API key, set via the ``LUMA_API_KEY`` environment variable (or a
``.env`` file). Create a key at https://luma.com/calendar/manage/api-keys.

Usage:
    export LUMA_API_KEY=secret-...
    python scripts/pull_luma_events.py
    python scripts/pull_luma_events.py --after 2026-01-01 --before 2026-12-31
    python scripts/pull_luma_events.py --limit 50 -o events.json
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone

import aiohttp

# Optional .env loading, mirroring the pattern used in tests/.
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

DEFAULT_BASE_URL = "https://public-api.luma.com"
LIST_EVENTS_PATH = "/v1/calendar/list-events"
PAGE_LIMIT = 50  # Luma default; max is 100.


async def fetch_events(
    api_key,
    *,
    after=None,
    before=None,
    limit=None,
    base_url=DEFAULT_BASE_URL,
):
    """Fetch event entries from Luma, following pagination cursors.

    Returns a list of event entry dicts. Raises RuntimeError on a non-200
    response so failures surface clearly.
    """
    url = base_url.rstrip("/") + LIST_EVENTS_PATH
    headers = {"x-luma-api-key": api_key}
    params = {"pagination_limit": str(PAGE_LIMIT)}
    if after:
        params["after"] = after
    if before:
        params["before"] = before

    events = []
    async with aiohttp.ClientSession(headers=headers) as session:
        while True:
            async with session.get(url, params=params) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    raise RuntimeError(
                        f"Luma API returned {resp.status}: {body}"
                    )
                data = await resp.json()

            events.extend(data.get("entries", []))
            if limit is not None and len(events) >= limit:
                return events[:limit]

            if not data.get("has_more") or not data.get("next_cursor"):
                return events
            params["pagination_cursor"] = data["next_cursor"]


def _parse_args():
    parser = argparse.ArgumentParser(description="Pull events from Luma.")
    parser.add_argument("--after", help="Only events at/after this date (YYYY-MM-DD).")
    parser.add_argument("--before", help="Only events at/before this date (YYYY-MM-DD).")
    parser.add_argument("--limit", type=int, help="Max number of events to fetch.")
    parser.add_argument("-o", "--output", help="Output JSON file path.")
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help="Override the Luma API base URL (for testing).",
    )
    return parser.parse_args()


async def main():
    args = _parse_args()

    api_key = os.getenv("LUMA_API_KEY")
    if not api_key:
        sys.exit("Error: LUMA_API_KEY is not set. Export it or add it to a .env file.")

    fetched_at = datetime.now(timezone.utc).isoformat()
    events = await fetch_events(
        api_key,
        after=args.after,
        before=args.before,
        limit=args.limit,
        base_url=args.base_url,
    )

    output = args.output or f"luma_events_{fetched_at.replace(':', '').replace('-', '')}.json"
    with open(output, "w", encoding="utf-8") as f:
        json.dump(
            {"fetched_at": fetched_at, "count": len(events), "events": events},
            f,
            indent=2,
            ensure_ascii=False,
        )
    print(f"Wrote {len(events)} events to {output}")


if __name__ == "__main__":
    asyncio.run(main())
