# Production OpenTelemetry Collector Blueprints

## 1. Hardened Collector Config (OTTL PII Scrubbing + Tail Sampling + Resilient Export)

```yaml
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317
        max_recv_msg_size_mib: 16
      http:
        endpoint: 0.0.0.0:4318

processors:
  memory_limiter:
    check_interval: 1s
    limit_percentage: 75
    spike_limit_percentage: 15

  k8sattributes:
    auth_type: serviceAccount
    extract:
      metadata:
        - k8s.namespace.name
        - k8s.pod.name
        - k8s.deployment.name
        - k8s.node.name

  transform/redact:
    error_mode: ignore
    trace_statements:
      - context: span
        statements:
          - delete_key(attributes, "http.request.header.authorization")
          - delete_key(attributes, "http.request.header.cookie")
          - replace_pattern(attributes["url.full"], "(?i)(api_key|token|password)=[^&]+", "$1=[REDACTED]")
    log_statements:
      - context: log
        statements:
          - delete_key(attributes, "password")
          - delete_key(attributes, "api_key")
          - delete_key(attributes, "authorization")
          - replace_pattern(body, "(?i)Bearer\\s+[A-Za-z0-9._~+/=-]+", "Bearer [REDACTED]")

  tail_sampling:
    decision_wait: 10s
    num_traces: 50000
    policies:
      - name: keep-errors
        type: status_code
        status_code:
          status_codes: [ERROR]
      - name: keep-slow-p99
        type: latency
        latency:
          threshold_ms: 2000
      - name: baseline-sample
        type: probabilistic
        probabilistic:
          sampling_percentage: 10

  batch:
    send_batch_size: 1024
    send_batch_max_size: 2048
    timeout: 5s

exporters:
  otlp/backend:
    endpoint: ${env:OTEL_BACKEND_ENDPOINT}
    headers:
      Authorization: "Bearer ${env:OTEL_BACKEND_TOKEN}"
    retry_on_failure:
      enabled: true
      initial_interval: 5s
      max_interval: 30s
      max_elapsed_time: 300s
    sending_queue:
      enabled: true
      num_consumers: 10
      queue_size: 5000

extensions:
  health_check:
    endpoint: 0.0.0.0:13133

service:
  extensions: [health_check]
  telemetry:
    metrics:
      level: detailed
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, k8sattributes, transform/redact, tail_sampling, batch]
      exporters: [otlp/backend]
    metrics:
      receivers: [otlp]
      processors: [memory_limiter, k8sattributes, batch]
      exporters: [otlp/backend]
    logs:
      receivers: [otlp]
      processors: [memory_limiter, k8sattributes, transform/redact, batch]
      exporters: [otlp/backend]
```

---

## 2. Two-Tier Kubernetes Architecture (DaemonSet Agent -> Load-Balanced Gateway)

When using `tail_sampling` in Kubernetes with `>1` Gateway replica, DaemonSet agents **must** export traces via the `loadbalancing` exporter (`routing_key: traceID`) so all spans of a single trace land on the same stateful Gateway pod:

```yaml
# On DaemonSet Agent:
exporters:
  loadbalancing:
    routing_key: traceID
    protocol:
      otlp:
        tls:
          insecure: true
    resolver:
      dns:
        hostname: otel-gateway-headless.observability.svc.cluster.local
        port: "4317"
```
