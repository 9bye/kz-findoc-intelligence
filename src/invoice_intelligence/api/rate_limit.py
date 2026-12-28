"""Sliding-window rate limiters (in-memory and DB-backed for serverless deployments)."""

from collections import deque
from datetime import UTC, datetime, timedelta
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import Request
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from invoice_intelligence.db.models import RateLimitEventRecord


class SlidingWindowRateLimiter:
    """Simple per-bucket, per-client sliding-window limiter with stale-key pruning."""

    def __init__(self, window_seconds: float = 3600.0) -> None:
        self._window_seconds = float(window_seconds)
        self._lock = Lock()
        self._events: dict[tuple[str, str], deque[float]] = {}
        self._last_prune: float = monotonic()

    def _prune_stale_locked(self, cutoff: float, now: float) -> None:
        if now - self._last_prune < self._window_seconds / 4 and len(self._events) < 2048:
            return
        stale_keys = [
            key for key, queue in self._events.items() if not queue or queue[-1] <= cutoff
        ]
        for key in stale_keys:
            self._events.pop(key, None)
        self._last_prune = now

    def check(self, bucket: str, key: str, limit: int) -> tuple[bool, int]:
        """Record an attempt if allowed; return ``(allowed, retry_after_seconds)``."""
        now = monotonic()
        cutoff = now - self._window_seconds
        composite = (bucket, key)
        with self._lock:
            self._prune_stale_locked(cutoff, now)
            queue = self._events.get(composite)
            if queue is None:
                queue = deque()
                self._events[composite] = queue
            while queue and queue[0] <= cutoff:
                queue.popleft()
            if len(queue) >= limit:
                retry_after = max(1, ceil(self._window_seconds - (now - queue[0])))
                return False, retry_after
            queue.append(now)
            return True, 0


def extract_client_ip(request: Request) -> str:
    """Return best-effort client IP, respecting reverse-proxy ``X-Forwarded-For``."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first_ip = forwarded.split(",", 1)[0].strip()
        if first_ip:
            return first_ip
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


class DatabaseRateLimiter:
    """DB-backed sliding-window rate limiter shared across serverless instances."""

    def __init__(self, window_seconds: float = 3600.0) -> None:
        self._window_seconds = float(window_seconds)

    async def check(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        bucket: str,
        key: str,
        limit: int,
    ) -> tuple[bool, int]:
        """Record an attempt if allowed; return ``(allowed, retry_after_seconds)``."""
        now = datetime.now(UTC)
        cutoff = now - timedelta(seconds=self._window_seconds)
        safe_key = (key or "unknown")[:128]
        safe_bucket = bucket[:32]

        async with session_factory() as session:
            if session.bind is not None and session.bind.dialect.name == "postgresql":
                await session.execute(
                    text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                    {"lock_key": f"rl:{safe_bucket}:{safe_key}"},
                )
            await session.execute(
                delete(RateLimitEventRecord).where(
                    RateLimitEventRecord.bucket == safe_bucket,
                    RateLimitEventRecord.client_key == safe_key,
                    RateLimitEventRecord.created_at <= cutoff,
                )
            )
            rows = list(
                (
                    await session.execute(
                        select(RateLimitEventRecord.created_at)
                        .where(
                            RateLimitEventRecord.bucket == safe_bucket,
                            RateLimitEventRecord.client_key == safe_key,
                        )
                        .order_by(RateLimitEventRecord.created_at.asc())
                    )
                )
                .scalars()
                .all()
            )
            if len(rows) >= limit:
                oldest = rows[0]
                if oldest.tzinfo is None:
                    oldest = oldest.replace(tzinfo=UTC)
                remaining = self._window_seconds - (now - oldest).total_seconds()
                await session.commit()
                return False, max(1, ceil(remaining))

            session.add(
                RateLimitEventRecord(
                    bucket=safe_bucket,
                    client_key=safe_key,
                    created_at=now,
                )
            )
            await session.commit()
            return True, 0
