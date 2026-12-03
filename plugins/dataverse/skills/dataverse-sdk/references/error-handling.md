# Dataverse Service Protection Limits, `429 Retry-After` & Error Handling

## 1. Service Protection Limits (Per User, Per Web Server, 5-Min Window)

1. **Request Count**: `6,000` requests / 300s (`0x80072322`)
2. **Cumulative Execution Time**: `1,200` seconds (20 minutes) / 300s (`0x80072321`)
3. **Concurrent Requests**: `52` concurrent requests (`0x80072326`)

Monitor live remaining budget on every response:
- `x-ms-ratelimit-burst-remaining-xrm-requests` - Remaining requests in window
- `x-ms-ratelimit-time-remaining-xrm-requests` - Remaining server execution seconds
- **`x-ms-dop-hint`** - Recommended degree of parallelism for concurrent batch workers

---

## 2. Resilient Retry Loop Honoring `Retry-After` & Jitter

```python
import random
import time
from typing import Callable, TypeVar

T = TypeVar("T")

def call_with_dataverse_retry(fn: Callable[[], T], max_retries: int = 5) -> T:
    """Retry transient Dataverse 429/502/503/504 errors honoring Retry-After."""
    for attempt in range(max_retries + 1):
        try:
            return fn()
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            is_transient = getattr(exc, "is_transient", False) or status in {408, 429, 500, 502, 503, 504}
            if not is_transient or attempt >= max_retries:
                raise
            retry_after = getattr(exc, "retry_after", None)
            wait = float(retry_after) if retry_after else min(60.0, (2 ** attempt) + random.uniform(0.1, 1.0))
            time.sleep(wait)
    raise RuntimeError("Unreachable")
```

---

## 3. Scaling Throughput Without Hitting `429`
1. **Pool Multiple Application Users**: When legitimate enterprise migration throughput exceeds `6,000 req / 5 min`, distribute batches across 2–4 dedicated Entra App Registrations (each Application User gets an independent per-user Service Protection bucket, subject to environment capacity).
2. **Bypass Unnecessary Sync Logic During Migration**: Only when migrating pre-validated historical data with elevated admin privilege, pass header `MSCRM.BypassCustomPluginExecution: true` or `BypassBusinessLogicExecution: CustomSync,CustomAsync` to avoid burning execution time in downstream plug-ins.
3. **Project Only Needed Columns**: Never omit `$select` or pass `ColumnSet(true)`.
