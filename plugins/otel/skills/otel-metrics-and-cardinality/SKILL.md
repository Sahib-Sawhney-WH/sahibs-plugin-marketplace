---
name: otel-metrics-and-cardinality
description: "Design OpenTelemetry Counter, UpDownCounter, Histogram, and ObservableGauge instruments with bounded label cardinality, custom latency buckets, and trace Exemplars."
---

# OpenTelemetry Metrics, Cardinality Protection & Exemplars

Prevent Prometheus/Mimir/CloudWatch series explosions while preserving instant drill-down from p99 latency spikes to exact request traces.

## References
- **Stable `SemConv v1.29+` attributes**: [semconv-v1-29-and-genai.md](../otel-shared/references/semconv-v1-29-and-genai.md)
- **SemConv version matrix & forbidden attributes**: [semconv-version-matrix-and-forbidden-attributes.md](../otel-shared/references/semconv-version-matrix-and-forbidden-attributes.md)
- **Cardinality rules (`OTEL-003`, `OTEL-SPAN-001`)**: [error-codes-and-anti-patterns.md](../otel-shared/references/error-codes-and-anti-patterns.md)

---

## 1. Choosing the Right Instrument

| Instrument | Monotonic? | Sync/Async | When to Use |
| :--- | :--- | :--- | :--- |
| `Counter` | Yes (`>= 0`) | Sync `.add()` | Request counts, items processed, errors, tokens consumed |
| `UpDownCounter` | No (`+/-`) | Sync `.add()` | In-flight requests, active WebSocket connections, queue depth deltas |
| `Histogram` | N/A | Sync `.record()` | Request latency (`s`), payload sizes (`By`), LLM operation duration (`s`) |
| `ObservableGauge` | N/A | Async callback | CPU/heap usage, connection pool utilization, DB lag |

## 2. The Cardinality Budget Formula (`OTEL-003`)

Total time series per metric = `product(unique values of each attribute) * replicas`.
- **Safe Attributes**: `http.request.method` (8), `http.route` (`/orders/{id}`, ~50), `http.response.status_code` (~15), `error.type` (~20).
- **Forbidden Metric Attributes**: `user_id`, `user.id`, `request_id`, `trace_id`, `span_id`, `session_id`, `order_id`, `email`, `client.address`, raw `url.full`, or raw exception messages.
- **How to Debug Specific Users/Orders**: Attach `user.id` and `order.id` to **Spans** and **Structured Logs**, and enable **Exemplars** on Histograms (`AlwaysOn` or `TraceBased` exemplar filter, default in OTel SDK when recorded inside an active sampled span) so clicking a p99 bucket in Grafana opens the exact trace.

## 3. Explicit Histogram Buckets for Long-Running Workflows & AI Calls

Default OTel HTTP buckets top out around `10s` (or `10000ms`), lumping every 15s-300s LLM or workflow execution into `+Inf`. Register explicit `View` bucket boundaries in seconds (`s`):

```python
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.view import ExplicitBucketHistogramAggregation, View

WORKFLOW_AND_LLM_VIEW = View(
    instrument_name="workflow.run.duration",
    aggregation=ExplicitBucketHistogramAggregation(
        boundaries=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0, 900.0]
    ),
)
```
