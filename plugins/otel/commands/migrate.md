---
description: "Migrate legacy print()/classic vendor SDKs, OpenCensus/OpenTracing, and retired SemConv attributes to OpenTelemetry v1.29+"
---

# `/otel:migrate` - Legacy Telemetry & Logging Migration

Incrementally migrate legacy logging and tracing to OpenTelemetry (`SemConv v1.29+`):
1. Inventory legacy SDKs (`opencensus`, `opentracing`, classic App Insights / X-Ray SDKs), unstructured logs (`OLOG-001/002`), and retired attributes (`OTEL-004`) via `validate_otel_code.py`.
2. Replace legacy SDKs cleanly (avoid running classic vendor SDKs side-by-side with OTel to prevent double-billing and broken parent spans).
3. Update dashboards/alerts to `SemConv v1.29+` names and verify with `validate_otel_code.py` + `validate_otel_config.py`.
