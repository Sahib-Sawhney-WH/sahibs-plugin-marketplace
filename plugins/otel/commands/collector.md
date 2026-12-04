---
description: "Scaffold and validate a production OpenTelemetry Collector DaemonSet, tail-sampling Gateway, or Kubernetes OpenTelemetryCollector CRD"
---

# `/otel:collector` - Production OTel Collector Pipeline

Generate hardened OpenTelemetry Collector configurations using `skills/otel-collector-and-pipelines/SKILL.md` and `skills/otel-collector-and-pipelines/references/collector-production-blueprints.md`.

## Workflow
1. Enforce canonical processor order: `memory_limiter` FIRST -> `k8sattributes`/`resourcedetection` -> `transform/redact` (OTTL PII scrubbing) -> `tail_sampling` -> `batch` LAST.
2. Use `${env:VAR}` for all exporter headers/endpoints and enable `retry_on_failure` + `sending_queue`.
3. When deploying multi-replica `tail_sampling` Gateways, include a DaemonSet `loadbalancing` exporter (`routing_key: traceID`).
4. Validate output with `python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_config.py" <file>`.
