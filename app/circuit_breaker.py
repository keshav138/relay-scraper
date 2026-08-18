"""
Circuit breaker for the fetch pipeline.

States:
  CLOSED     -> normal operation, requests go through
  OPEN       -> too many consecutive failures; requests are skipped entirely
               (we don't hammer a source that's blocking us) until cooldown expires
  HALF_OPEN  -> cooldown expired, allow exactly one trial request to test recovery

This is what answers "what keeps the pipeline running instead of silently
failing" -- the breaker state + last-known-good fallback (storage.py) means
the API always has something to serve, and failure is visible, not silent.
"""

import time
from enum import Enum
from app.config import FAILURE_THRESHOLD, OPEN_STATE_COOLDOWN_SECONDS


class BreakerState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    def __init__(self):
        self.state = BreakerState.CLOSED
        self.consecutive_failures = 0
        self.opened_at: float | None = None

    def allow_request(self) -> bool:
        if self.state == BreakerState.CLOSED:
            return True
        if self.state == BreakerState.OPEN:
            if self.opened_at and (time.time() - self.opened_at) >= OPEN_STATE_COOLDOWN_SECONDS:
                self.state = BreakerState.HALF_OPEN
                return True
            return False
        if self.state == BreakerState.HALF_OPEN:
            return True
        return False

    def record_success(self):
        self.consecutive_failures = 0
        self.state = BreakerState.CLOSED
        self.opened_at = None

    def record_failure(self):
        self.consecutive_failures += 1
        if self.state == BreakerState.HALF_OPEN:
            # trial request failed -> straight back to open, reset cooldown
            self.state = BreakerState.OPEN
            self.opened_at = time.time()
            return
        if self.consecutive_failures >= FAILURE_THRESHOLD:
            self.state = BreakerState.OPEN
            self.opened_at = time.time()

    def status(self) -> dict:
        return {
            "state": self.state.value,
            "consecutive_failures": self.consecutive_failures,
            "opened_at": self.opened_at,
        }
