---
description: "Provision Grafana Metrics-Traces-Logs correlation datasources (Prometheus/Mimir, Tempo, Loki) and RED/SLO dashboards"
---

# `/otel:grafana` - Grafana Correlation & Dashboards-as-Code

Configure one-click `Metrics -> Exemplar -> Trace -> Structured Logs` correlation using `skills/otel-sre-slos-and-dashboards/SKILL.md`:
1. Configure `exemplarTraceIdDestinations` on Prometheus/Mimir, `tracesToLogsV2` (`filterByTraceID: true`) on Tempo/Jaeger, and `derivedFields` (`trace_id`) on Loki.
2. Scaffold RED (Rate, Errors, Duration) and error-budget burn-rate panels matching `SemConv v1.29+` metric names.
