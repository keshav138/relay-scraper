"""
SQLite persistence.

Two tables:
  jobs        -- current known-good job listings (upserted by external_id)
  fetch_runs  -- history of every fetch attempt (success/failure, timestamp,
                 record count) used for the /health endpoint and to prove
                 "last known good" isn't just a claim.

We upsert into `jobs` only on a successful, schema-validated fetch. A failed
run never touches `jobs`, so stale-but-valid data keeps serving automatically.
"""

import sqlite3
from datetime import datetime
from contextlib import contextmanager
from app.config import DATABASE_PATH
from app.models import JobRecord

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    external_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT,
    remote INTEGER NOT NULL DEFAULT 0,
    url TEXT NOT NULL,
    tags TEXT,
    posted_at TEXT,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fetch_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    success INTEGER NOT NULL,
    records_fetched INTEGER DEFAULT 0,
    records_dropped_drift INTEGER DEFAULT 0,
    error TEXT
);
"""


@contextmanager
def get_conn():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def upsert_jobs(records: list[JobRecord]):
    with get_conn() as conn:
        for r in records:
            conn.execute(
                """
                INSERT INTO jobs (external_id, title, company, location, remote, url, tags, posted_at, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(external_id) DO UPDATE SET
                    title=excluded.title, company=excluded.company, location=excluded.location,
                    remote=excluded.remote, url=excluded.url, tags=excluded.tags,
                    posted_at=excluded.posted_at, fetched_at=excluded.fetched_at
                """,
                (
                    r.external_id, r.title, r.company, r.location, int(r.remote), r.url,
                    ",".join(r.tags), r.posted_at.isoformat() if r.posted_at else None,
                    r.fetched_at.isoformat(),
                ),
            )


def get_all_jobs() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY fetched_at DESC").fetchall()
        return [dict(row) for row in rows]


def record_run_start() -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO fetch_runs (started_at, success) VALUES (?, 0)",
            (datetime.utcnow().isoformat(),),
        )
        return cur.lastrowid


def record_run_end(run_id: int, success: bool, records_fetched: int = 0,
                    records_dropped_drift: int = 0, error: str | None = None):
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE fetch_runs
            SET finished_at = ?, success = ?, records_fetched = ?,
                records_dropped_drift = ?, error = ?
            WHERE id = ?
            """,
            (datetime.utcnow().isoformat(), int(success), records_fetched,
             records_dropped_drift, error, run_id),
        )


def get_last_run() -> dict | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM fetch_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def get_last_successful_run() -> dict | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM fetch_runs WHERE success = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None
