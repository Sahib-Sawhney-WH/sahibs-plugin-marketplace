---
description: "Design cardinality-safe OpenTelemetry Counters, UpDownCounters, Histograms, custom latency Views, and trace Exemplars"
---

# `/otel:metrics` - Cardinality-Safe Metrics & Exemplars

Design and audit OpenTelemetry metrics using `skills/otel-metrics-and-cardinality/SKILL.md`:
1. Keep metric attributes strictly low-cardinality (`http.request.method`, `http.route`, `http.response.status_code`, `error.type`) and ban `user_id`, `request_id`, `trace_id`, `order_id`, `email`, and `url.full` (`OTEL-003`).
2. Register explicit histogram bucket `View` boundaries in seconds (`s`) for long-running workflows, jobs, and LLM calls.
3. Verify zero `OTEL-003` violations with `validate_otel_code.py`.
