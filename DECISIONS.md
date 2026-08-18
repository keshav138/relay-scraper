# DECISIONS.md

## Pipeline

```
Scheduler
   ↓
Fetcher — paced (sliding-window token bucket) + jittered + rotating headers
   ↓
Retry with backoff (on failure)
   ↓
Schema validator — catches drift, drops bad records only
   ↓
Circuit breaker — trips after repeated failures, cools down, tries again
   ↓
Storage — only updated on success (this is what makes "last known good" work)
   ↓
API — always serves last good data, even mid-outage
```

## Key implementation choices

- Async requests, paced with a token bucket + random delay (not fixed sleep)
- Rate limiter uses a sliding window, not a fixed one — it drops old timestamps continuously instead of resetting on a clock tick, so there's no burst-at-the-reset pattern
- Rotating header/User-Agent sets per fetch, so no single fingerprint is hammering the source
- Retry with exponential backoff for one-off failures
- Circuit breaker for sustained failures — stops hitting a blocked source instead of retrying forever
- Every record validated against a schema before storage — bad/missing fields get dropped and logged, not silently inserted
- Storage only ever updated on a successful run, so the API never goes empty just because one fetch failed

## 1. Why this approach instead of the simple version (`requests.get()` in a loop)

A basic script has two problems: it looks nothing like a real browser, and it has no way to notice or recover from being blocked.

On the first point — things like missing browser headers, a `python-requests` User-Agent, and perfectly even timing between requests are all easy tells. Rotating headers and randomizing delays fixes the "looks like a bot" problem at the source instead of trying to dodge detection after the fact.

On the second point — a plain script either works or crashes. There's nothing in between. My pipeline treats "the source is blocking us" as its own state (the circuit breaker), so it can back off and recover instead of just failing.

## 2. One trade-off, and what I'd do with more time

I built header/identity rotation, but not real proxy/IP rotation. Doesn't matter for Arbeitnow, but for a real hostile source, IP-based blocking is usually the first wall you hit. I didn't fake this — building it properly needs real proxy infrastructure, which wasn't right for a few-hour build. Instead I built the fetcher so a proxy pool can be dropped in later without rewriting anything.

With a real week: add proxy rotation, a headless-browser fallback for JS-heavy sites, and persistent sessions/cookies so each identity looks like one continuous visit instead of separate hits.

## 3. Where I used AI, and what I checked myself

Used Claude for architecture discussion and generating the first pass of each file. Before accepting anything, I made sure I understood and could explain: why token-bucket over fixed delay, why the circuit breaker has three states, and why storage only updates on success. I verified it worked by testing schema-drift handling manually, confirming the app runs and all routes work, and running a real fetch against Arbeitnow end-to-end.

## 4. Why this stack

- **Python + async (`httpx` + `asyncio`)** — scraping is I/O-bound, not CPU-bound; you're mostly waiting on network responses. Async lets the fetcher handle pacing, retries, and multiple in-flight considerations without blocking threads for something that's just waiting.
- **FastAPI** — needed a way to actually demo the pipeline live (serve jobs + health status), not just log to a file. FastAPI is fast to stand up, async-native so it fits naturally with the fetcher, and gives free interactive docs at `/docs` for the follow-up call.
- **Pydantic** — used for the job schema specifically because it validates *and* fails loudly with a clear error, which is what schema-drift detection needs — I don't want a bad record silently becoming `None` fields, I want to know it broke and why.
- **SQLite** — no separate DB server to set up or pay for on a free host, but still gives real persistence and queryable run history, which is what makes "last known good" and the health endpoint possible. Would swap for Postgres if this were a multi-instance production system.
- **Plain HTML/CSS/JS frontend, no framework** — it's a single status page with one interactive button and some polling; React would be unnecessary weight and one more thing to explain in the call for no real benefit.
