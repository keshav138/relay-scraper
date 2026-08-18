"""
Runs the fetcher on a loop in the background so the API always has
reasonably fresh data without a request ever triggering a live scrape
(keeps request latency independent of source health).
"""

import asyncio
from app.config import FETCH_INTERVAL_SECONDS
from app.fetcher import JobFetcher

_last_result: dict = {}


async def scheduler_loop(fetcher: JobFetcher):
    global _last_result
    while True:
        _last_result = await fetcher.run_once()
        await asyncio.sleep(FETCH_INTERVAL_SECONDS)


def get_last_result() -> dict:
    return _last_result
