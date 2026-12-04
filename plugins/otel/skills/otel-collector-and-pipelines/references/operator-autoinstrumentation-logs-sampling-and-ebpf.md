# Kubernetes Operator Zero-Code Instrumentation, `filelog` Pipelines, Sampling, Declarative SDKs & eBPF/Profiling

Production blueprints for zero-code Kubernetes OpenTelemetry Operator `Instrumentation` CRDs, node-level `filelog` CRI/JSON container log collection, Head vs Tail sampling, declarative SDK YAML configuration, OpenTelemetry eBPF Instrumentation (`OBI`), and continuous OTLP profiling (`otti` / `profiles`).

---

## 1. Kubernetes OpenTelemetry Operator Zero-Code Auto-Instrumentation (`kind: Instrumentation`)

The OpenTelemetry Operator (`opentelemetry-operator`) injects language agents via mutating admission webhooks and init containers without modifying application Dockerfiles.

### Cluster / Namespace `Instrumentation` CRD
```yaml
apiVersion: opentelemetry.io/v1alpha1
kind: Instrumentation
metadata:
  name: prod-autoinstrumentation
  namespace: observability
spec:
  exporter:
    endpoint: http://otel-agent.observability.svc.cluster.local:4318
  propagators:
    - tracecontext
    - baggage
  sampler:
    type: parentbased_traceidratio
    argument: "0.25"
  env:
    - name: OTEL_RESOURCE_ATTRIBUTES
      value: deployment.environment.name=production
    - name: OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT
      value: "false"
  java:
    image: ghcr.io/open-telemetry/opentelemetry-operator/autoinstrumentation-java:2.11.0
  dotnet:
    image: ghcr.io/open-telemetry/opentelemetry-operator/autoinstrumentation-dotnet:1.9.0
  python:
    image: ghcr.io/open-telemetry/opentelemetry-operator/autoinstrumentation-python:0.50b0
    env:
      - name: OTEL_EXPORTER_OTLP_PROTOCOL
        value: http/protobuf
  nodejs:
    image: ghcr.io/open-telemetry/opentelemetry-operator/autoinstrumentation-nodejs:0.56.0
  go:
    image: ghcr.io/open-telemetry/opentelemetry-go-instrumentation/autoinstrumentation-go:v0.19.0-alpha
```

### Pod Template Annotations by Runtime
Attach the matching annotation under `spec.template.metadata.annotations` on `Deployment` / `StatefulSet` manifests:
- **Java (`JVM 8+`)**: `instrumentation.opentelemetry.io/inject-java: "observability/prod-autoinstrumentation"`
- **.NET (`glibc` vs Alpine `musl`)**: `instrumentation.opentelemetry.io/inject-dotnet: "observability/prod-autoinstrumentation"` (add `instrumentation.opentelemetry.io/inject-dotnet-auto-runtime: "linux-musl-x64"` on Alpine containers)
- **Python**: `instrumentation.opentelemetry.io/inject-python: "observability/prod-autoinstrumentation"`
- **Node.js**: `instrumentation.opentelemetry.io/inject-nodejs: "observability/prod-autoinstrumentation"`
- **Go (eBPF sidecar)**: `instrumentation.opentelemetry.io/inject-go: "observability/prod-autoinstrumentation"` plus `instrumentation.opentelemetry.io/otel-go-auto-target-exe: "/app/orders-server"`
- **Multi-Container Pods**: Scope injection with `instrumentation.opentelemetry.io/container-names: "app"` so sidecars are skipped.

---

## 2. Container Log Collection Pipeline (`filelog` Receiver + CRI + JSON Parser)

Run `filelog` inside a **DaemonSet Collector** with `/var/log/pods` mounted read-only and `file_storage` persisted on hostPath so pod restarts never re-ship or drop log lines. Always **exclude** the Collector's own pod logs to prevent recursive log storms:

```yaml
extensions:
  health_check:
    endpoint: 0.0.0.0:13133
  file_storage/checkpoints:
    directory: /var/lib/otelcol/file_storage
    timeout: 10s

receivers:
  filelog/containers:
    include:
      - /var/log/pods/*/*/*.log
    exclude:
      # Critical: exclude the Collector pod itself to prevent infinite log loops
      - /var/log/pods/observability_otel-agent-*/*/*.log
    start_at: end
    include_file_path: true
    include_file_name: false
    storage: file_storage/checkpoints
    operators:
      # 1. Parse containerd / CRI-O / Docker envelope & reassemble split lines
      - id: container-parser
        type: container
        add_metadata_from_filepath: true
      # 2. Parse structured single-line JSON logs when body starts with '{'
      - id: extract-json
        type: json_parser
        if: 'body matches "^\\s*\\{"'
        parse_from: body
        parse_to: attributes
        on_error: send_quiet
      # 3. Promote W3C trace_id & span_id into OTLP LogRecord TraceId/SpanId fields
      - id: trace-correlation
        type: trace_parser
        if: 'attributes.trace_id != nil'
        trace_id:
          parse_from: attributes.trace_id
        span_id:
          parse_from: attributes.span_id
        on_error: send_quiet
      # 4. Normalize severity level into OTLP SeverityNumber / SeverityText
      - id: severity-normalization
        type: severity_parser
        if: 'attributes.level != nil'
        parse_from: attributes.level
        on_error: send_quiet

processors:
  memory_limiter:
    check_interval: 1s
    limit_percentage: 75
    spike_limit_percentage: 15
  k8sattributes:
    extract:
      metadata: [k8s.namespace.name, k8s.pod.name, k8s.deployment.name, k8s.node.name]
  transform/redact:
    error_mode: ignore
    log_statements:
      - context: log
        statements:
          - delete_key(attributes, "password")
          - delete_key(attributes, "authorization")
          - replace_pattern(body, "(?i)Bearer\\s+[A-Za-z0-9._~+/=-]+", "Bearer [REDACTED]")
  batch:
    send_batch_size: 1024
    timeout: 5s

exporters:
  otlp/gateway:
    endpoint: otel-gateway.observability.svc.cluster.local:4317
    tls:
      insecure: true

service:
  extensions: [health_check, file_storage/checkpoints]
  pipelines:
    logs/containers:
      receivers: [filelog/containers]
      processors: [memory_limiter, k8sattributes, transform/redact, batch]
      exporters: [otlp/gateway]
```

---

## 3. Head Sampling vs Tail Sampling (`ParentBased` + `tail_sampling`)

| Dimension | SDK Head Sampling (`ParentBased(TraceIdRatioBased)`) | Collector Tail Sampling (`tail_sampling` Processor) |
| :--- | :--- | :--- |
| **Decision Point** | At root span creation inside the ingress SDK | After trace completion (`decision_wait: 5s-15s`) in stateful Gateway |
| **Captures 100% of Errors & p99 Spikes?** | **No** - outcome is unknown when the trace starts | **Yes** - retains all `ERROR` and high-latency traces plus baseline % |
| **Infrastructure Cost** | Near-zero memory; drops unsampled spans immediately in-process | Stateful memory buffer (`num_traces`) + mandatory `traceID` load-balancing |
| **Best Practice** | Set `10%-100%` `parentbased_traceidratio` at edge (never bare `traceidratio`, which breaks child traces!) | Run `spanmetrics` **before** `tail_sampling` so RED metrics reflect 100% of traffic, then `tail_sampling` **before** `batch` (`OCOL-003`) |

### Two-Pipeline `spanmetrics` + Composite `tail_sampling` Gateway YAML
```yaml
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317

processors:
  memory_limiter:
    check_interval: 1s
    limit_percentage: 75
    spike_limit_percentage: 15
  tail_sampling:
    decision_wait: 10s
    num_traces: 100000
    expected_new_traces_per_sec: 2000
    policies:
      - name: drop-noisy-health-probes
        type: drop
        drop:
          drop_sub_policy:
            - name: health-routes
              type: string_attribute
              string_attribute:
                key: url.path
                values: [/health, /healthz, /readyz, /livez]
      - name: keep-all-errors
        type: status_code
        status_code:
          status_codes: [ERROR]
      - name: keep-slow-traces
        type: latency
        latency:
          threshold_ms: 1500
      - name: baseline-probabilistic
        type: probabilistic
        probabilistic:
          sampling_percentage: 5
  batch:
    send_batch_size: 1024
    timeout: 5s

connectors:
  spanmetrics:
    histogram:
      explicit:
        buckets: [5ms, 10ms, 25ms, 50ms, 100ms, 250ms, 500ms, 1s, 2.5s, 5s, 10s]
    exemplars:
      enabled: true

exporters:
  otlp/traces:
    endpoint: ${env:OTEL_TRACES_ENDPOINT}
    retry_on_failure:
      enabled: true
    sending_queue:
      enabled: true
  otlp/metrics:
    endpoint: ${env:OTEL_METRICS_ENDPOINT}
    retry_on_failure:
      enabled: true
    sending_queue:
      enabled: true

service:
  pipelines:
    # 1. Compute 100%-accurate RED metrics + Exemplars BEFORE tail sampling drops spans
    traces/full-to-metrics:
      receivers: [otlp]
      processors: [memory_limiter]
      exporters: [spanmetrics]
    # 2. Tail-sample traces BEFORE batching
    traces/sampled:
      receivers: [otlp]
      processors: [memory_limiter, tail_sampling, batch]
      exporters: [otlp/traces]
    metrics/red:
      receivers: [spanmetrics]
      processors: [memory_limiter, batch]
      exporters: [otlp/metrics]
```

---

## 4. Declarative OpenTelemetry SDK YAML Configuration (`OTEL_EXPERIMENTAL_CONFIG_FILE`)

Instead of scattering dozens of `OTEL_*` environment variables, Java, Go, JS, and .NET/Python SDKs increasingly support the CNCF declarative configuration schema (`otel-sdk-config.yaml`):

```yaml
file_format: "0.3"
disabled: false

resource:
  attributes:
    - name: service.name
      value: ${OTEL_SERVICE_NAME:-orders-api}
    - name: deployment.environment.name
      value: ${DEPLOYMENT_ENV:-production}

propagator:
  composite: [tracecontext, baggage]

tracer_provider:
  sampler:
    parent_based:
      root:
        trace_id_ratio_based:
          ratio: 0.25
  processors:
    - batch:
        schedule_delay: 5000
        max_queue_size: 2048
        max_export_batch_size: 512
        exporter:
          otlp:
            protocol: grpc
            endpoint: http://localhost:4317

meter_provider:
  readers:
    - periodic:
        interval: 15000
        exporter:
          otlp:
            protocol: grpc
            endpoint: http://localhost:4317
  views:
    - selector:
        instrument_name: gen_ai.client.operation.duration
      stream:
        aggregation:
          explicit_bucket_histogram:
            boundaries: [0.01, 0.04, 0.16, 0.64, 2.56, 10.24, 40.96, 81.92]
```

---

## 5. OpenTelemetry eBPF Instrumentation (`OBI`) & Continuous OTLP Profiling (`profiles`)

### Zero-Code Kernel & TLS Instrumentation via `OBI`
**OpenTelemetry eBPF Instrumentation (`OBI`, donated from Grafana Beyla to CNCF OpenTelemetry)** attaches kernel kprobes/sockops and userspace uprobes (`crypto/tls` in Go, `libssl.so` OpenSSL/BoringSSL in Node/Python/Rust/C++) to emit `SemConv v1.29+` HTTP, gRPC, SQL, Redis, and Kafka spans + RED metrics with `<1-2%` CPU overhead and zero code edits:

```yaml
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: otel-ebpf-instrumentation
  namespace: observability
spec:
  selector:
    matchLabels:
      app: obi
  template:
    metadata:
      labels:
        app: obi
    spec:
      hostPID: true
      serviceAccountName: obi-reader
      containers:
        - name: obi
          image: ghcr.io/open-telemetry/opentelemetry-ebpf-instrumentation/ebpf-instrument:main
          securityContext:
            privileged: true # or capabilities: [BPF, SYS_PTRACE, NET_RAW, PERFMON, SYS_RESOURCE]
          env:
            - name: OTEL_EBPF_KUBE_METADATA_ENABLE
              value: "autodetect"
            - name: OTEL_EBPF_OPEN_PORT
              value: "80,443,8000-8999"
            - name: OTEL_EXPORTER_OTLP_ENDPOINT
              value: "http://otel-agent.observability.svc.cluster.local:4317"
```

### Continuous OTLP Profiling (`profiles` Signal & `otti` Trace-Profile Correlation)
OpenTelemetry's 4th signal (`profiles`, `opentelemetry.proto.profiles.v1development`) streams low-overhead (`~19-99 Hz`) whole-host eBPF CPU/off-CPU stack samples from `opentelemetry-ebpf-profiler` through a Collector `profiles` pipeline (`otelcol-ebpf-profiler` / Contrib). When SDKs enable **OpenTelemetry Thread/Task Context (`otti` / custom TLS span context labels)**, each stack sample carries the active `trace_id` and `span_id`, allowing engineers in Grafana Pyroscope / Cloud Profiler to jump from a slow span directly to the exact line-level CPU flamegraph:

```yaml
receivers:
  otlp:
    protocols:
      grpc:
        endpoint: 0.0.0.0:4317

processors:
  memory_limiter:
    check_interval: 1s
    limit_percentage: 75
  k8sattributes: {}
  resourcedetection:
    detectors: [env, system]

exporters:
  otlp/profiles:
    endpoint: ${env:OTEL_PROFILES_ENDPOINT}
    tls:
      insecure: false

service:
  pipelines:
    # Note: profiles pipeline omits `batch` where Collector distributions do not yet support profile batching
    profiles:
      receivers: [otlp]
      processors: [memory_limiter, k8sattributes, resourcedetection]
      exporters: [otlp/profiles]
```
