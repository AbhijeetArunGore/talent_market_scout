# Redis Responsibilities & Key Families

| Key Pattern | Purpose | TTL | Invalidation |
| :--- | :--- | :--- | :--- |
| `tms:cache:brief:{thread_id}` | Cached serialized `MarketBrief` JSON | `REDIS_CACHE_TTL_SECONDS` (`300s`) | Invalidated on `approve` / `upsert_report` |
| `tms:ratelimit:{scope}:{client_id}:{minute}` | Fixed-window API rate limit counter | `65s` | Automatic TTL expiry |

## Failure Policy

- **Cache:** Redis failures degrade gracefully to database reads (`cache_misses` & `redis_failures` incremented).
- **Rate Limiting:** Controlled by `RATE_LIMIT_FAIL_CLOSED`:
  - `true` (strict multi-node): rejects requests with HTTP `503` when Redis is unavailable.
  - `false` (local single-node dev): falls back to an in-process fixed-window counter.
