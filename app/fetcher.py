"""
Fetch pipeline: pulls raw listings from the source, paces requests,
rotates identity, retries with backoff, validates each record against
the schema (catching drift), and hands clean records to storage.

This is the piece that would need the least rework to point at a hostile
source instead of Arbeitnow -- rate_limiter, identity rotation, and retry
logic are all source-agnostic.
"""

import asyncio
import random
import time
import httpx

from app.config import (
    ARBEITNOW_URL, IDENTITY_POOL, MAX_REQUESTS_PER_WINDOW, WINDOW_SECONDS,
    MIN_JITTER_SECONDS, MAX_JITTER_SECONDS, MAX_RETRIES_PER_REQUEST,
    BACKOFF_BASE_SECONDS,
)
from app.models import JobRecord, SchemaDriftError
from app.circuit_breaker import CircuitBreaker
from app import storage


class TokenBucketLimiter:
    """Caps requests to N per window; blocks the caller until a slot frees up."""

    def __init__(self, max_requests: int, window_seconds: float):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._timestamps: list[float] = []
        self._lock = asyncio.Lock()

    async def acquire(self):
        async with self._lock:
            now = time.time()
            self._timestamps = [t for t in self._timestamps if now - t < self.window_seconds]
            if len(self._timestamps) >= self.max_requests:
                sleep_for = self.window_seconds - (now - self._timestamps[0])
                if sleep_for > 0:
                    await asyncio.sleep(sleep_for)
            self._timestamps.append(time.time())

    def current_count(self) -> int:
        now = time.time()
        self._timestamps = [t for t in self._timestamps if now - t < self.window_seconds]
        return len(self._timestamps)


class JobFetcher:
    def __init__(self, breaker: CircuitBreaker):
        self.breaker = breaker
        self.limiter = TokenBucketLimiter(MAX_REQUESTS_PER_WINDOW, WINDOW_SECONDS)

    def _pick_identity(self) -> dict:
        return random.choice(IDENTITY_POOL)

    async def _jitter(self):
        await asyncio.sleep(random.uniform(MIN_JITTER_SECONDS, MAX_JITTER_SECONDS))

    async def _fetch_raw(self, client: httpx.AsyncClient) -> list[dict]:
        """Single fetch attempt against the source. Raises on failure."""
        headers = self._pick_identity()
        resp = await client.get(ARBEITNOW_URL, headers=headers, timeout=10.0)
        resp.raise_for_status()
        data = resp.json()
        return data.get("data", [])

    async def _fetch_with_retry(self, client: httpx.AsyncClient) -> list[dict]:
        last_exc = None
        for attempt in range(MAX_RETRIES_PER_REQUEST):
            await self.limiter.acquire()
            await self._jitter()
            try:
                return await self._fetch_raw(client)
            except (httpx.HTTPStatusError, httpx.TransportError) as e:
                last_exc = e
                backoff = BACKOFF_BASE_SECONDS * (2 ** attempt)
                await asyncio.sleep(backoff)
        raise last_exc

    def _normalize(self, raw: dict) -> JobRecord:
        try:
            return JobRecord(
                external_id=str(raw.get("slug") or raw.get("url") or raw.get("title", "")),
                title=raw.get("title", ""),
                company=raw.get("company_name", ""),
                location=raw.get("location"),
                remote=bool(raw.get("remote", False)),
                url=raw.get("url", ""),
                tags=raw.get("tags", []) or [],
            )
        except Exception as e:
            raise SchemaDriftError(raw, e)

    async def run_once(self) -> dict:
        """One full fetch cycle. Returns a summary dict for logging/health."""
        if not self.breaker.allow_request():
            return {"skipped": True, "reason": "circuit_breaker_open"}

        run_id = storage.record_run_start()
        try:
            async with httpx.AsyncClient() as client:
                raw_items = await self._fetch_with_retry(client)

            clean_records = []
            dropped = 0
            for raw in raw_items:
                try:
                    clean_records.append(self._normalize(raw))
                except SchemaDriftError:
                    dropped += 1

            storage.upsert_jobs(clean_records)
            self.breaker.record_success()
            storage.record_run_end(
                run_id, success=True,
                records_fetched=len(clean_records),
                records_dropped_drift=dropped,
            )
            return {
                "skipped": False, "success": True,
                "fetched": len(clean_records), "dropped_drift": dropped,
            }

        except Exception as e:
            self.breaker.record_failure()
            storage.record_run_end(run_id, success=False, error=str(e))
            return {"skipped": False, "success": False, "error": str(e)}
