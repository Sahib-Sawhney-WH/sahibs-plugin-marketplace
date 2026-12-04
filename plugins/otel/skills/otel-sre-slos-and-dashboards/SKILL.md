---
name: otel-sre-slos-and-dashboards
description: "Generate Google SRE multi-window, multi-burn-rate PrometheusRule SLO alerts, OTel Collector health alerts, and Grafana Traces-Logs-Metrics correlation dashboards."
---

# SRE Error-Budget SLOs, Burn-Rate Alerts & Grafana Correlation

Replace noisy static-threshold pager spam with Google SRE multi-window, multi-burn-rate SLO alerts and one-click `Metrics -> Traces -> Logs` Grafana correlation.

## Automated SLO & Dashboard Generator CLI

Generate verified `PrometheusRule` multi-burn-rate YAML and Grafana correlation datasource snippets for any service:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/generate_slo_alerts.py" \
  --service orders-api --slo 99.9 --metric-type http --emit-dir ./monitoring
```

> **Resource Label Note**: By default, OTLP -> Prometheus/Mimir maps `service.name` (`service.namespace`/`service.name`) onto the `job` label (`--service-label job`). Pass `--service-label service_name` when Collector `resource_to_telemetry_conversion.enabled: true` or Mimir `promote_resource_attributes: [service.name]` is enabled.

---

## 1. Multi-Window, Multi-Burn-Rate Alerting Math

For a 30-day error budget (`1 - SLO`, e.g. `0.001` for `99.9%`):
- **Page - Fast Burn (`14.4x` over `1h` AND `5m`, `for: 2m`)**: Consumes 2% of monthly budget in 1 hour; `5m` short window ensures the alert clears within minutes once mitigated.
- **Page - Sustained Burn (`6x` over `6h` AND `30m`, `for: 5m`)**: Consumes 5% of monthly budget in 6 hours.
- **Ticket - Slow Burn (`1x` over `3d` AND `6h`, `for: 15m`)**: Alerts on gradual degradation before monthly budget exhaustion without waking engineers at 3 AM.

## 2. Collector Self-Monitoring Alerts (Never Fly Blind)

Always alert on the Collector itself (`otelcol_*` metrics; note `otelcol-contrib >= 0.114` omits `_total` by default unless `without_type_suffix: false` is set):
- `rate({__name__=~"otelcol_processor_refused_spans(_total)?"}[5m]) > 0` (`memory_limiter` shedding load - scale Collector pods).
- `rate({__name__=~"otelcol_exporter_(send|enqueue)_failed_spans(_total)?"}[5m]) > 0` or `rate({__name__=~"otelcol_exporter_(send|enqueue)_failed_log_records(_total)?"}[5m]) > 0` (backend auth/network failure or full `sending_queue`).
- `otelcol_exporter_queue_size / otelcol_exporter_queue_capacity > 0.85` (queue nearing drop threshold).

## 3. Grafana `Metrics <-> Traces <-> Logs` Correlation

Wire Grafana provisioning (`datasources.yaml`) so engineers click from a Prometheus histogram exemplar -> Tempo trace -> Loki JSON logs filtered by `trace_id`:

```yaml
apiVersion: 1
datasources:
  - name: Prometheus
    type: prometheus
    uid: prom
    url: http://mimir:9009/prometheus
    jsonData:
      exemplarTraceIdDestinations:
        - name: trace_id
          datasourceUid: tempo
  - name: Tempo
    type: tempo
    uid: tempo
    url: http://tempo:3200
    jsonData:
      tracesToLogsV2:
        datasourceUid: loki
        filterByTraceID: true
        spanStartTimeShift: "-1m"
        spanEndTimeShift: "1m"
  - name: Loki
    type: loki
    uid: loki
    url: http://loki:3100
    jsonData:
      derivedFields:
        - name: TraceID
          matcherType: label
          matcherRegex: "trace_id"
          url: "$${__value.raw}"
          datasourceUid: tempo
```
