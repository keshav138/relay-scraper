"""
FastAPI entrypoint.

Endpoints:
  GET /jobs           -- current job listings (always serves last-known-good,
                          never empty just because a fetch is mid-failure)
  GET /health         -- circuit breaker state, last run, last successful run
  POST /trigger-fetch -- manually kick a fetch cycle (useful for the demo/grader)

On startup: initializes SQLite and launches the background scheduler loop.
"""

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app import storage, scheduler
from app.fetcher import JobFetcher
from app.circuit_breaker import CircuitBreaker
from app.config import (
    MAX_REQUESTS_PER_WINDOW, WINDOW_SECONDS, FAILURE_THRESHOLD, FETCH_INTERVAL_SECONDS,
)

breaker = CircuitBreaker()
fetcher = JobFetcher(breaker)


@asynccontextmanager
async def lifespan(app: FastAPI):
    storage.init_db()
    task = asyncio.create_task(scheduler.scheduler_loop(fetcher))
    yield
    task.cancel()


app = FastAPI(title="Job Ingestion Demo", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def dashboard():
    return FileResponse("templates/index.html")


@app.get("/jobs")
def list_jobs():
    return {"jobs": storage.get_all_jobs()}


@app.get("/health")
def health():
    return {
        "circuit_breaker": breaker.status(),
        "last_run": storage.get_last_run(),
        "last_successful_run": storage.get_last_successful_run(),
        "last_scheduler_result": scheduler.get_last_result(),
        "limits": {
            "requests_in_window": fetcher.limiter.current_count(),
            "max_requests_per_window": MAX_REQUESTS_PER_WINDOW,
            "window_seconds": WINDOW_SECONDS,
            "failure_threshold": FAILURE_THRESHOLD,
            "fetch_interval_seconds": FETCH_INTERVAL_SECONDS,
        },
    }


@app.post("/trigger-fetch")
async def trigger_fetch():
    result = await fetcher.run_once()
    return result
