"""Thread-safe in-memory sliding-window rate limiter for public demo deployments."""

from collections import deque
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import Request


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
