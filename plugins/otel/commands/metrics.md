---
description: "Design cardinality-safe OpenTelemetry Counters, UpDownCounters, Histograms, custom latency Views, and trace Exemplars"
---

# `/otel:metrics` - Cardinality-Safe Metrics & Exemplars

Design and audit OpenTelemetry instruments, bucket `View`s, and Exemplars using `${CLAUDE_PLUGIN_ROOT}/skills/otel-metrics-and-cardinality/SKILL.md`.

## Procedural Checklist
- [ ] **1. Audit Existing Instruments**: Scan for `OTEL-003`, `OTEL-004`, and `OTEL-SPAN-001` violations:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" <target>
  ```
- [ ] **2. Pick Correct Instrument Types**:
  - `Counter` for monotonic totals, `UpDownCounter` for active in-flight/queue counts, `Histogram` for durations (`s`) and sizes (`By`), `ObservableGauge` for async callbacks.
- [ ] **3. Enforce Strict Cardinality Budgets (`OTEL-003`)**:
  - Allow only bounded dimensions (`http.request.method`, `http.route`, `http.response.status_code`, `db.operation.name`, `error.type`).
  - Ban `user.id`, `user_id`, `request_id`, `trace_id`, `span_id`, `order_id`, `email`, `client.address`, and `url.full` on metric attributes.
- [ ] **4. Register Custom Views & Exemplars**:
  - Configure `ExplicitBucketHistogramAggregation` in seconds (`0.1s`..`900s`) for long-running workflows/LLM calls and keep `TraceBased` Exemplars enabled so p99 buckets link directly to traces.
- [ ] **5. Re-Validate**: Confirm zero `OTEL-003` or `OTEL-004` findings with `validate_otel_code.py`.
