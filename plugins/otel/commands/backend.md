---
description: "Connect vendor-neutral OTLP telemetry to Grafana LGTM, Azure Monitor / App Insights, AWS ADOT / AMP, Google Cloud Telemetry, or ClickHouse"
---

# `/otel:backend` - Cloud & Open-Source OTLP Backend Setup

Wire OTLP export without vendor SDK lock-in using `skills/otel-cloud-backends/SKILL.md`:
- Keep application code pure OTLP (`:4317` / `:4318`) and configure Workload Identity / IRSA / Pod Identity / `${env:TOKEN}` inside the Collector exporter, validating with `validate_otel_config.py`.
