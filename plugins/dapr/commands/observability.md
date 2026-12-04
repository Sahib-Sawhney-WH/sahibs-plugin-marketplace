---
description: "Configure 100% open-source OpenTelemetry tracing, Dapr 1.19 workflow latency buckets, Prometheus PodMonitors/alerts, OpenInference agent spans, and Grafana dashboards"
---

# `/dapr:observability` - Open-Source Dapr & Agent Observability

Scaffold production observability for Dapr 1.19+ and `dapr-agents` 1.x using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-cloud-and-kubernetes/references/observability-sre-and-alerts.md` and `${CLAUDE_PLUGIN_ROOT}/skills/dapr-agents/references/observability-and-dotnet.md` (100% CNCF OpenTelemetry, Prometheus, Grafana, Zipkin/Tempo/Jaeger).

## Workflow

1. **Sidecar `Configuration` (`dapr.io/v1alpha1`)**:
   - Configure `spec.tracing.otel` (`protocol: grpc`, `samplingRate: "0.1"` in prod / `"1"` in dev; omit app-level `spec.mtls` in Kubernetes).
   - Bound HTTP metric cardinality via `spec.metrics.http.increasedCardinality: false` + `pathMatching`.
   - For multi-minute Workflows/Agents (Dapr 1.19+), configure `spec.metrics.workflow.latencyDistributionBuckets` + `latencyDistributionUnits: "1s"` so long runs don't saturate millisecond buckets.
2. **`dapr-agents` OpenInference Spans**:
   - Configure `AgentObservabilityConfig(enabled=True, tracing_enabled=True, tracing_exporter=AgentTracingExporter.OTLP_GRPC, endpoint="http://otel-collector:4317", service_name=...)`.
3. **Kubernetes Scraping, Alerts & Dashboards**:
   - Generate `PodMonitor` manifests for `dapr.io/sidecar-injected: "true"` (`:9090/metrics`) and `dapr-system` control plane.
   - Generate `PrometheusRule` alerts (sidecar 5xx rate, DLQ/PubSub ingress failures, workflow failure rate, Scheduler readiness/etcd quota).
   - Enable `--set dapr_scheduler.etcdMetrics=extensive` when importing the official Dapr 1.19 Workflow & Scheduler Grafana dashboards.
4. **Verify**:
   - Validate all generated manifests with `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" <path> --mode k8s`.

## Examples

```text
/dapr:observability k8s --namespace production
/dapr:observability agent --exporter otlp_grpc
```
