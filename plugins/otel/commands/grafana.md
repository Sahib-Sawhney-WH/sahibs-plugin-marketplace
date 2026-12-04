---
description: "Provision Grafana Metrics-Traces-Logs correlation datasources (Prometheus/Mimir, Tempo, Loki) and RED/SLO dashboards"
---

# `/otel:grafana` - Grafana Correlation & Dashboards-as-Code

Provision one-click `Metrics -> Exemplar -> Trace -> Structured JSON Logs` correlation and RED/SLO dashboards using `${CLAUDE_PLUGIN_ROOT}/skills/otel-sre-slos-and-dashboards/SKILL.md`.

## Procedural Checklist
- [ ] **1. Wire Prometheus / Mimir -> Tempo Exemplars**:
  - Add `exemplarTraceIdDestinations` (`name: trace_id`, `datasourceUid: tempo`) in `datasources.yaml` so p99 histogram exemplars link directly to traces.
- [ ] **2. Wire Tempo -> Loki Trace-to-Logs (`tracesToLogsV2`)**:
  - Configure `datasourceUid: loki`, `filterByTraceID: true`, `spanStartTimeShift: "-1m"`, and `spanEndTimeShift: "1m"` for instant span-scoped log retrieval.
- [ ] **3. Wire Loki -> Tempo Log-to-Trace (`derivedFields`)**:
  - Extract `trace_id` from structured JSON/OTLP log labels or fields (`url: "$${__value.raw}"`, `datasourceUid: tempo`).
- [ ] **4. Align RED & GenAI Panels to `SemConv v1.29+`**:
  - Query `http_server_request_duration_seconds_*`, `rpc_server_call_duration_seconds_*`, `db_client_operation_duration_seconds_*`, and `gen_ai_client_token_usage_*` (matching `job` or `service_name` resource promotion).
- [ ] **5. Add Collector & SLO Panels**:
  - Include error-budget burn-rate panels (`14.4x`, `6x`, `1x`) alongside Collector queue utilization (`otelcol_exporter_queue_size / otelcol_exporter_queue_capacity`) and drop rate panels.
