from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Any, Optional

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RedisCoordinator:
    """
    Optional Redis client for rate limiting, short-lived caching, and token revocations.
    Gracefully falls back to thread-safe in-memory structures when Redis is unavailable.
    """

    def __init__(self) -> None:
        self._client = None
        self._available = False
        self._lock = Lock()
        self._rate_buckets: dict[str, deque[float]] = defaultdict(deque)
        self._mem_cache: dict[str, tuple[float, Any]] = {}

    def connect(self) -> bool:
        settings = get_settings()
        if not settings.redis_url.strip():
            self._available = False
            return False
        try:
            import redis

            client = redis.Redis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
            )
            client.ping()
            self._client = client
            self._available = True
            logger.info("Connected to Redis at %s", settings.redis_url)
            return True
        except Exception as exc:
            self._client = None
            self._available = False
            logger.info("Redis unavailable (%s); using in-process fallback.", exc)
            return False

    @property
    def is_available(self) -> bool:
        return self._available

    def health(self) -> dict[str, Any]:
        if self._client is not None:
            try:
                self._client.ping()
                self._available = True
                return {"status": "healthy", "mode": "redis"}
            except Exception as exc:
                self._available = False
                return {"status": "degraded", "mode": "in_memory_fallback", "error": str(exc)}
        return {"status": "not_configured", "mode": "in_memory_fallback"}

    def check_rate_limit(self, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        """Sliding window rate limit check. Returns (allowed, remaining)."""
        now = time.time()
        if self._available and self._client is not None:
            try:
                pipe = self._client.pipeline()
                pipe.zremrangebyscore(key, 0, now - window_seconds)
                pipe.zadd(key, {f"{now}-{id(pipe)}": now})
                pipe.zcard(key)
                pipe.expire(key, window_seconds + 1)
                _, _, count, _ = pipe.execute()
                remaining = max(0, limit - int(count))
                return int(count) <= limit, remaining
            except Exception:
                self._available = False

        with self._lock:
            bucket = self._rate_buckets[key]
            cutoff = now - window_seconds
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                return False, 0
            bucket.append(now)
            return True, max(0, limit - len(bucket))

    def set_cache(self, key: str, value: str, ttl_seconds: int = 60) -> None:
        if self._available and self._client is not None:
            try:
                self._client.setex(key, ttl_seconds, value)
                return
            except Exception:
                self._available = False
        with self._lock:
            self._mem_cache[key] = (time.time() + ttl_seconds, value)

    def get_cache(self, key: str) -> Optional[str]:
        if self._available and self._client is not None:
            try:
                return self._client.get(key)
            except Exception:
                self._available = False
        with self._lock:
            item = self._mem_cache.get(key)
            if not item:
                return None
            exp, val = item
            if time.time() > exp:
                self._mem_cache.pop(key, None)
                return None
            return val


redis_coordinator = RedisCoordinator()
