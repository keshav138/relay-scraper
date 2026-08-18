"""
Central config: identity pool (User-Agent + header sets), pacing/rate-limit
constants, and circuit breaker thresholds.

Kept separate from logic so identity rotation and rate limits can be tuned
or swapped (e.g. for a hostile source) without touching fetcher code.
"""

# --- Source ---
ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"

# --- Identity pool ---
# Rotated per fetch cycle to avoid a single static fingerprint making all
# requests. Each identity = one realistic header set (order matters for
# real browsers; we keep it consistent per identity, not per-request).
IDENTITY_POOL = [
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
    },
    {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
                       "(KHTML, like Gecko) Version/17.4 Safari/605.1.15",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
    },
    {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-GB,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
    },
]

# --- Pacing (token bucket) ---
MAX_REQUESTS_PER_WINDOW = 5      # requests allowed per window
WINDOW_SECONDS = 10               # window length
MIN_JITTER_SECONDS = 0.5          # randomized delay floor between requests
MAX_JITTER_SECONDS = 2.5          # randomized delay ceiling

# --- Retry / backoff ---
MAX_RETRIES_PER_REQUEST = 3
BACKOFF_BASE_SECONDS = 1.0        # 1s -> 2s -> 4s ...

# --- Circuit breaker ---
FAILURE_THRESHOLD = 4             # consecutive failures before breaker trips
OPEN_STATE_COOLDOWN_SECONDS = 60  # how long breaker stays open before retry attempt

# --- Scheduler ---
FETCH_INTERVAL_SECONDS = 120      # how often a full fetch cycle runs

# --- Storage ---
DATABASE_PATH = "jobs.db"
