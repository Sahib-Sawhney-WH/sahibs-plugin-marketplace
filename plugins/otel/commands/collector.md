---
description: "Scaffold and validate a production OpenTelemetry Collector DaemonSet, tail-sampling Gateway, or Kubernetes OpenTelemetryCollector CRD"
---

# `/otel:collector` - Production OTel Collector Pipeline

Scaffold crash-proof OpenTelemetry Collector (`otelcol-contrib`) or Kubernetes Operator CRDs using `${CLAUDE_PLUGIN_ROOT}/skills/otel-collector-and-pipelines/SKILL.md`, `${CLAUDE_PLUGIN_ROOT}/skills/otel-collector-and-pipelines/references/collector-production-blueprints.md`, and `${CLAUDE_PLUGIN_ROOT}/skills/otel-collector-and-pipelines/references/operator-autoinstrumentation-logs-sampling-and-ebpf.md`.

## Procedural Checklist
- [ ] **1. Select Architecture**: Choose single-tier DaemonSet/Sidecar, two-tier DaemonSet Agent (`loadbalancing` `routing_key: traceID`) -> stateful `tail_sampling` Gateway, or K8s Operator `OpenTelemetryCollector` + `Instrumentation` CRDs.
- [ ] **2. Configure Receivers & Log Shippers**: Enable `otlp` (`:4317`/`:4318`) and, on Kubernetes nodes, `filelog` (`/var/log/pods/*/*/*.log` with `container` CRI parser, `file_storage` offset checkpointing, and Collector self-log exclusion).
- [ ] **3. Enforce Processor Order (`OCOL-002`, `OCOL-003`)**:
  - Place `memory_limiter` (`check_interval: 1s`, `limit_percentage: 75`, `spike_limit_percentage: 15`) **first** in every pipeline.
  - Order downstream processors: `k8sattributes` -> `resourcedetection` -> `transform/redact` (OTTL PII scrubbing) -> `tail_sampling` -> `batch` **last**.
- [ ] **4. Harden Secrets, Connectors & Queues (`OCOL-001`, `OCOL-004..006`)**:
  - Reference credentials via `${env:VAR}` / `${file:...}`, wire connectors (`spanmetrics`) as both exporter and receiver, and configure `retry_on_failure` + `sending_queue`.
- [ ] **5. Validate Generated YAML**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_config.py" <collector.yaml>
  ```
