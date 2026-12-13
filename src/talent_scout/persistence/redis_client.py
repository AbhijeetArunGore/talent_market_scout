"""Redis cache and distributed rate-limiting client with explicit failure policy."""

import time
from collections import defaultdict
from typing import Any

import redis.asyncio as aioredis
from redis.exceptions import RedisError

from talent_scout.config.settings import Settings
from talent_scout.exceptions import ExternalServiceError, TalentScoutError
from talent_scout.observability.logging import get_logger
from talent_scout.observability.metrics import OperationalMetrics

logger = get_logger(__name__)


class RateLimitExceededError(TalentScoutError):
    """Raised when a caller exceeds the configured request rate limit."""

    def __init__(self, message: str, *, retry_after: int = 60) -> None:
        super().__init__(
            message,
            code="rate_limit_exceeded",
            status_code=429,
            details={"retry_after_seconds": retry_after},
        )
        self.retry_after = retry_after


class RedisManager:
    """Manages Redis connection pool, bounded caching, and distributed rate limiting."""

    def __init__(
        self,
        settings: Settings,
        *,
        metrics: OperationalMetrics | None = None,
        client: aioredis.Redis | None = None,
    ) -> None:
        self.settings = settings
        self.metrics = metrics or OperationalMetrics()
        self._external_client = client
        self._owned_client: aioredis.Redis | None = None
        self._local_windows: dict[str, int] = defaultdict(int)

        if client is None and settings.redis_url is not None:
            raw_url = settings.redis_url.get_secret_value().strip()
            if raw_url:
                self._owned_client = aioredis.from_url(
                    raw_url,
                    socket_timeout=settings.redis_timeout,
                    socket_connect_timeout=settings.redis_timeout,
                    max_connections=20,
                    decode_responses=True,
                )

    @property
    def client(self) -> aioredis.Redis | None:
        """Return active Redis client if configured."""
        return self._external_client or self._owned_client

    async def ping(self) -> bool:
        """Check Redis connectivity safely."""
        if self.client is None:
            return False
        try:
            return bool(await self.client.ping())
        except RedisError as exc:
            self.metrics.redis_failures += 1
            logger.warning("redis_ping_failed", error_type=type(exc).__name__)
            return False

    async def get_cached_json(self, key: str) -> str | None:
        """Fetch a cached JSON string from Redis, recording hit/miss metrics."""
        if self.client is None:
            self.metrics.cache_misses += 1
            return None
        try:
            val = await self.client.get(key)
            if val is not None:
                self.metrics.cache_hits += 1
                return str(val)
            self.metrics.cache_misses += 1
            return None
        except RedisError as exc:
            self.metrics.redis_failures += 1
            self.metrics.cache_misses += 1
            logger.warning("redis_cache_get_failed", error_type=type(exc).__name__)
            return None

    async def set_cached_json(
        self, key: str, value: str, *, ttl_seconds: int | None = None
    ) -> None:
        """Store a JSON string in Redis with an explicit TTL."""
        if self.client is None:
            return
        ttl = ttl_seconds or self.settings.redis_cache_ttl_seconds
        try:
            await self.client.set(key, value, ex=ttl)
        except RedisError as exc:
            self.metrics.redis_failures += 1
            logger.warning("redis_cache_set_failed", error_type=type(exc).__name__)

    async def invalidate_key(self, key: str) -> None:
        """Delete a cached key explicitly."""
        if self.client is None:
            return
        try:
            await self.client.delete(key)
        except RedisError as exc:
            self.metrics.redis_failures += 1
            logger.warning("redis_cache_delete_failed", error_type=type(exc).__name__)

    async def check_rate_limit(
        self,
        *,
        scope: str,
        client_id: str,
        limit_per_minute: int,
    ) -> None:
        """Enforce fixed-window rate limiting with explicit fail-closed/fallback policy."""
        if not self.settings.rate_limit_enabled:
            return

        bucket = int(time.time() // 60)
        key = f"tms:ratelimit:{scope}:{client_id}:{bucket}"

        if self.client is not None:
            try:
                count = await self.client.incr(key)
                if count == 1:
                    await self.client.expire(key, 65)
                if int(count) > limit_per_minute:
                    self.metrics.rate_limit_rejections += 1
                    raise RateLimitExceededError(
                        f"Rate limit exceeded for '{scope}' ({limit_per_minute}/min)."
                    )
                return
            except RateLimitExceededError:
                raise
            except RedisError as exc:
                self.metrics.redis_failures += 1
                logger.warning("redis_rate_limit_failed", error_type=type(exc).__name__)
                if self.settings.rate_limit_fail_closed:
                    raise ExternalServiceError(
                        "Rate-limiting service unavailable; request rejected.",
                        details={"code": "rate_limiter_unavailable"},
                    ) from exc

        elif self.settings.rate_limit_fail_closed:
            raise ExternalServiceError(
                "Rate-limiting service is not configured; request rejected.",
                details={"code": "rate_limiter_unavailable"},
            )

        # Explicit local in-process fallback when fail_closed=False
        self._local_windows[key] += 1
        if len(self._local_windows) > 1000:
            self._local_windows.clear()
        if self._local_windows[key] > limit_per_minute:
            self.metrics.rate_limit_rejections += 1
            raise RateLimitExceededError(
                f"Rate limit exceeded for '{scope}' ({limit_per_minute}/min)."
            )

    async def close(self) -> None:
        """Close owned Redis client resources cleanly."""
        if self._owned_client is not None:
            aclose_fn: Any = getattr(self._owned_client, "aclose", None)
            if callable(aclose_fn):
                await aclose_fn()
            else:
                await self._owned_client.close()
            self._owned_client = None
