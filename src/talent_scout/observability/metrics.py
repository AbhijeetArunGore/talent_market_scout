"""Low-cardinality operational metrics preparing for Phase 9 Prometheus/OTel."""

from dataclasses import dataclass, field


@dataclass
class OperationalMetrics:
    """In-process low-cardinality operational counters (no thread_id labels)."""

    api_requests_total: int = 0
    api_errors_total: int = 0
    api_latency_ms_sum: float = 0.0
    db_failures_total: int = 0
    db_query_latency_ms_sum: float = 0.0
    cache_hits: int = 0
    cache_misses: int = 0
    redis_failures: int = 0
    rate_limit_rejections: int = 0
    worker_executions_total: int = 0
    worker_failures_total: int = 0
    worker_retries_total: int = 0
    lease_expiries_total: int = 0
    extra_counters: dict[str, int] = field(default_factory=dict)

    def snapshot(self) -> dict[str, int | float]:
        """Return a safe dictionary snapshot of current metrics."""
        avg_api_ms = (
            round(self.api_latency_ms_sum / self.api_requests_total, 2)
            if self.api_requests_total > 0
            else 0.0
        )
        return {
            "api_requests_total": self.api_requests_total,
            "api_errors_total": self.api_errors_total,
            "api_avg_latency_ms": avg_api_ms,
            "db_failures_total": self.db_failures_total,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "redis_failures": self.redis_failures,
            "rate_limit_rejections": self.rate_limit_rejections,
            "worker_executions_total": self.worker_executions_total,
            "worker_failures_total": self.worker_failures_total,
            "worker_retries_total": self.worker_retries_total,
        }
