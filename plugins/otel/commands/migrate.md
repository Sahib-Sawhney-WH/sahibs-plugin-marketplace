---
description: "Migrate legacy print()/classic vendor SDKs, OpenCensus/OpenTracing, and retired SemConv attributes to OpenTelemetry v1.29+"
---

# `/otel:migrate` - Legacy Telemetry & Logging Migration

Migrate legacy tracing, metrics, and unstructured logging to OpenTelemetry `SemConv v1.29+` using `${CLAUDE_PLUGIN_ROOT}/skills/otel-shared/references/semconv-version-matrix-and-forbidden-attributes.md`.

## Procedural Checklist
- [ ] **1. Inventory Legacy Dependencies & Schemas**:
  - Search manifests and source files for `opencensus`, `opentracing`, `jaeger-client`, classic `applicationinsights`, `aws-xray-sdk`, and retired Collector `logging` exporter or `azuremonitor.aad_auth`.
- [ ] **2. Remove Side-by-Side Classic Vendor SDKs**:
  - Replace classic vendor agents cleanly with pure OpenTelemetry SDKs + OTLP exporters (or Kubernetes Operator `kind: Instrumentation`) to avoid double ingestion billing and broken parent spans.
- [ ] **3. Upgrade Attributes to `SemConv v1.29+` & `SemConv-GenAI` (`OTEL-004`)**:
  - Migrate `http.method` -> `http.request.method`, `http.status_code` -> `http.response.status_code`, `net.peer.name` -> `server.address`, `db.statement` -> `db.query.text`, `deployment.environment` -> `deployment.environment.name`, and `gen_ai.system` -> `gen_ai.provider.name`.
- [ ] **4. Update Collector, Dashboards & SLO Queries**:
  - Migrate `logging` exporter -> `debug`, update `otelcol_*` Prometheus alert regexes for `0.114+`, and align PromQL panels to `*_duration_seconds_*`.
- [ ] **5. Run Full Code & Config Verification**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" .
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_config.py" .
  ```
