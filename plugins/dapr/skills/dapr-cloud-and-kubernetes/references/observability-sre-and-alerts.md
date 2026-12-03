# Production OpenTelemetry, Prometheus Scraping & SRE Alerting for Dapr

100% open-source CNCF observability stack for Dapr 1.19+ and `dapr-agents` 1.x using **OpenTelemetry Collector**, **Prometheus**, **Grafana**, and **Tempo / Jaeger** (zero proprietary SaaS agents required).

---

## 1. Dapr `Configuration` for Production OTLP Tracing & Metrics

Attach via pod annotation `dapr.io/config: "prod-observability"`:

```yaml
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: prod-observability
  namespace: production
spec:
  tracing:
    samplingRate: "0.1"   # 10% in high-QPS prod; use "1" in staging/dev
    otel:
      endpointAddress: "otel-collector.observability.svc.cluster.local:4317"
      isSecure: false
      protocol: grpc
  metrics:
    enabled: true
    # Bound cardinality by masking dynamic path IDs into route buckets:
    http:
      increasedCardinality: false
      pathMatching:
        - /orders/{orderId}
        - /agent/instances/{instanceId}
    # Dapr 1.19+: dedicated latency buckets in seconds for multi-minute Workflows & Agents
    # (prevents long runs from saturating default millisecond histogram buckets!)
    workflow:
      latencyDistributionUnits: "1s"
      latencyDistributionBuckets: [1, 5, 15, 30, 60, 180, 600, 1800]
```

> **Cardinality & Grafana Tip**: Never set `metrics.http.increasedCardinality: true` on high-cardinality REST paths (`/orders/<uuid>`) without `pathMatching`, or Prometheus time-series memory will explode! Import the official Dapr 1.19 Workflow & Scheduler dashboards from `github.com/dapr/dapr/tree/release-1.19/grafana` (pass `--set dapr_scheduler.etcdMetrics=extensive` on Helm for etcd panels).

---

## 2. OpenTelemetry Collector Config (`otel-collector-config.yaml`)

```yaml
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317
      http:
        endpoint: 0.0.0.0:4318

processors:
  memory_limiter:
    check_interval: 1s
    limit_mib: 512
    spike_limit_mib: 128
  batch:
    send_batch_size: 1024
    timeout: 2s

exporters:
  otlp/tempo:
    endpoint: tempo.observability.svc.cluster.local:4317
    tls:
      insecure: true
  prometheus:
    endpoint: 0.0.0.0:8889

service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [otlp/tempo]
    metrics:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [prometheus]
```

---

## 3. Prometheus `PodMonitor` for `daprd` Sidecars & `dapr-system` Control Plane

Every injected `daprd` sidecar exposes Prometheus metrics on `:9090/metrics` (`dapr.io/enable-metrics: "true"`, `dapr.io/metrics-port: "9090"`):

```yaml
apiVersion: monitoring.coreos.com/v1
kind: PodMonitor
metadata:
  name: dapr-sidecars
  namespace: observability
spec:
  namespaceSelector:
    any: true
  selector:
    matchLabels:
      dapr.io/sidecar-injected: "true"
  podMetricsEndpoints:
    - portNumber: 9090
      path: /metrics
      interval: 15s
---
apiVersion: monitoring.coreos.com/v1
kind: PodMonitor
metadata:
  name: dapr-control-plane
  namespace: observability
spec:
  namespaceSelector:
    matchNames:
      - dapr-system
  selector:
    matchExpressions:
      - key: app
        operator: In
        values:
          - dapr-operator
          - dapr-sentry
          - dapr-placement-server
          - dapr-scheduler-server
          - dapr-sidecar-injector
  podMetricsEndpoints:
    - portNumber: 9090
      path: /metrics
      interval: 15s
```

---

## 4. Battle-Tested `PrometheusRule` Alerts for Dapr Production Incidents

```yaml
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: dapr-sre-alerts
  namespace: observability
spec:
  groups:
    - name: dapr.runtime.rules
      rules:
        - alert: DaprSidecarHigh5xxRate
          expr: |
            sum by (app_id, namespace) (rate(dapr_http_server_response_count{status=~"5.."}[5m]))
            /
            clamp_min(sum by (app_id, namespace) (rate(dapr_http_server_response_count[5m])), 0.001) > 0.05
          for: 5m
          labels:
            severity: critical
          annotations:
            summary: "Dapr sidecar {{ $labels.namespace }}/{{ $labels.app_id }} >5% HTTP 5xx rate"

        - alert: DaprPubSubIngressFailures
          expr: |
            sum by (app_id, component, topic) (rate(dapr_component_pubsub_ingress_count{success="false"}[5m])) > 0.1
          for: 5m
          labels:
            severity: warning
          annotations:
            summary: "Pub/Sub consumer {{ $labels.app_id }} failing on topic {{ $labels.topic }} (check DLQ & Resiliency)"

        - alert: DaprWorkflowExecutionFailureSpike
          expr: |
            sum by (app_id, workflow_name) (increase(dapr_runtime_workflow_operation_count{status="failed"}[10m])) > 3
          for: 2m
          labels:
            severity: critical
          annotations:
            summary: "Workflow {{ $labels.workflow_name }} in {{ $labels.app_id }} has >3 failed executions in 10m"

        - alert: DaprResiliencyCircuitBreakerOpen
          expr: |
            sum by (app_id, name, namespace) (dapr_resiliency_breaker_state{state="open"}) > 0
          for: 2m
          labels:
            severity: warning
          annotations:
            summary: "Dapr Resiliency circuit breaker {{ $labels.name }} is OPEN on {{ $labels.app_id }}"

        - alert: DaprSentryCertSigningErrors
          expr: |
            sum(rate(dapr_sentry_cert_sign_failure_total[5m])) > 0
          for: 2m
          labels:
            severity: critical
          annotations:
            summary: "Dapr Sentry workload mTLS certificate signing is failing!"

        - alert: DaprSidecarMemoryNearLimit
          expr: |
            container_memory_working_set_bytes{container="daprd"}
            /
            kube_pod_container_resource_limits{container="daprd", resource="memory"} > 0.85
          for: 5m
          labels:
            severity: warning
          annotations:
            summary: "daprd sidecar in pod {{ $labels.pod }} exceeds 85% of sidecar-memory-limit"
```
