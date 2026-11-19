"""SQLite-backed sliding-window rate limits shared across backend workers."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from fastapi import HTTPException

RETENTION_SECONDS = 3600


class SqliteRateLimiter:
    """Count hits in a durable SQLite table so all workers see the same state."""

    def __init__(
        self,
        path: Path,
        bucket: str,
        limit: int,
        window_seconds: float,
    ) -> None:
        self.path = Path(path)
        self.bucket = bucket
        self.limit = max(1, limit)
        self.window_seconds = max(0.1, window_seconds)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS rate_limit_hits (
                    bucket TEXT NOT NULL,
                    client_key TEXT NOT NULL,
                    hit_at REAL NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_rate_limit_hits_lookup
                ON rate_limit_hits(bucket, client_key, hit_at)
                """
            )

    def check(self, key: str) -> None:
        now = time.time()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "DELETE FROM rate_limit_hits WHERE hit_at < ?",
                (now - RETENTION_SECONDS,),
            )
            count = db.execute(
                """
                SELECT COUNT(*) FROM rate_limit_hits
                WHERE bucket = ? AND client_key = ? AND hit_at >= ?
                """,
                (self.bucket, key, now - self.window_seconds),
            ).fetchone()[0]
            if count >= self.limit:
                db.rollback()
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait a moment.",
                )
            db.execute(
                """
                INSERT INTO rate_limit_hits (bucket, client_key, hit_at)
                VALUES (?, ?, ?)
                """,
                (self.bucket, key, now),
            )
            db.commit()
        finally:
            db.close()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA journal_mode = WAL")
        return db
