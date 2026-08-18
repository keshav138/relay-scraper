# Relay — Job Ingestion Pipeline

A demo ingestion pipeline that pulls job listings from a public API, built with the
rate-limiting, retry, and failure-recovery machinery you'd need against a source that
actively tries to block scrapers. Run against [Arbeitnow](https://www.arbeitnow.com/)
(a friendly, open API) as a safe stand-in for a hostile target — see
[`DECISIONS.md`](./DECISIONS.md) for the reasoning and design write-up.

## What it does

- Fetches job listings on a schedule, with pacing, jitter, and rotating request headers
- Retries transient failures with exponential backoff
- Trips a circuit breaker after repeated failures and cools down before retrying
- Validates every record against a schema — drops and logs malformed records instead of
  crashing or inserting bad data
- Only updates stored data on a successful run, so the API always serves the last known
  good data, even during an outage
- Ships a small live dashboard showing pipeline health and current listings

## Stack

Python, FastAPI, `httpx` (async), Pydantic, SQLite, plain HTML/CSS/JS frontend (Inter
font, no framework).

## Project structure

```
app/
  config.py          identity pool, rate limit / backoff / breaker constants
  models.py          JobRecord schema + SchemaDriftError
  circuit_breaker.py closed / open / half-open state machine
  storage.py         SQLite: jobs table + fetch_runs history
  fetcher.py         sliding-window limiter, retry/backoff, identity rotation, normalize
  scheduler.py       background loop running the fetcher on an interval
  main.py            FastAPI app: dashboard + API routes
templates/
  index.html         dashboard page
static/
  style.css
  app.js             polls /health and /jobs every 10s
```

## Running locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open `http://localhost:8000/` for the dashboard.

## API

| Route | Description |
|---|---|
| `GET /` | Live dashboard |
| `GET /jobs` | Current stored job listings (JSON) |
| `GET /health` | Circuit breaker state, run history, rate-limit stats |
| `POST /trigger-fetch` | Manually trigger a fetch cycle (used for live demos) |


## Scope note

This runs against Arbeitnow, a public API with no anti-bot measures — intentionally, to
avoid targeting a real platform's ToS or getting an account/IP banned. The pipeline
(pacing, identity rotation, retry, circuit breaker, schema validation) is built to be
source-agnostic; pointing it at a different, more hostile source would mean tuning the
constants in `config.py`, not rewriting the logic. What's deliberately not built —
proxy rotation, headless-browser fingerprint spoofing, CAPTCHA handling — is discussed
in `DECISIONS.md`.
