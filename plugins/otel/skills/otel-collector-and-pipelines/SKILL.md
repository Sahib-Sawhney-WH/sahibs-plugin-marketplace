---
name: otel-collector-and-pipelines
description: "Configure production OpenTelemetry Collector (otelcol-contrib) pipelines and Kubernetes Operator CRDs with memory_limiter ordering, OTTL PII redaction, tail_sampling, batching, and resilient OTLP export."
---

# OpenTelemetry Collector Topologies & Pipeline Hardening

Build crash-proof OpenTelemetry Collector (`otelcol-contrib`) configurations for Docker, VMs, and Kubernetes (`OpenTelemetryCollector` CRDs).

## References
- **DaemonSet agent, tail-sampling Gateway & K8s Operator CRDs**: [collector-production-blueprints.md](./references/collector-production-blueprints.md)
- **Zero-code K8s Operator `Instrumentation`, `filelog` CRI/JSON logs, Head vs Tail sampling, Declarative SDK YAML & OBI/eBPF profiling**: [operator-autoinstrumentation-logs-sampling-and-ebpf.md](./references/operator-autoinstrumentation-logs-sampling-and-ebpf.md)
- **SemConv & Collector component stability matrix**: [semconv-version-matrix-and-forbidden-attributes.md](../otel-shared/references/semconv-version-matrix-and-forbidden-attributes.md)
- **Collector validation rules (`OCOL-001..006`)**: [error-codes-and-anti-patterns.md](../otel-shared/references/error-codes-and-anti-patterns.md)

---

## Non-Negotiable Collector Rules

1. **Strict Processor Order (`OCOL-002`, `OCOL-003`)**:
   - Every pipeline (`traces`, `metrics`, `logs`) **must** list `memory_limiter` **first** (`check_interval: 1s`, `limit_percentage: 75`, `spike_limit_percentage: 15`) so traffic spikes apply backpressure instead of triggering Linux OOM-kills.
   - `tail_sampling` **must** run **before** `batch` (and requires trace-ID load-balancing across Gateway replicas so all spans of a trace reach the same sampler pod).
   - `batch` goes **last** right before exporters.
   - Canonical order: `[memory_limiter, k8sattributes, resourcedetection, transform/redact, tail_sampling, batch]`.

2. **Environment-Injected Secrets Only (`OCOL-004`)**:
   - Never hardcode vendor API keys or bearer tokens inside `exporters.*.headers`. Always reference `${env:OTEL_BACKEND_API_KEY}` mounted from a Kubernetes `Secret` or Workload Identity extension.

3. **Exporter Queues & Retries (`OCOL-006`)**:
   - Configure `retry_on_failure` (`enabled: true`, `initial_interval: 5s`, `max_interval: 30s`, `max_elapsed_time: 300s`) and `sending_queue` (`enabled: true`, `num_consumers: 10`, `queue_size: 5000`) on remote OTLP exporters so transient backend blips never drop telemetry.

4. **Zero Dead Components (`OCOL-001`, `OCOL-005`)**:
   - Every receiver, processor, and exporter referenced in `service.pipelines.*` must exist at top level, and unused components should be removed so operators never mistake dead blocks for active policy.

## Validate Any Collector Config Locally
```bash
python "${CLAUDE_SKILL_DIR}/../otel-review-and-validate/scripts/validate_otel_config.py" otel-collector.yaml
```
