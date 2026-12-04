---
description: "Connect vendor-neutral OTLP telemetry to Grafana LGTM, Azure Monitor / App Insights, AWS ADOT / AMP, Google Cloud Telemetry, or ClickHouse"
---

# `/otel:backend` - Cloud & Open-Source OTLP Backend Setup

Wire vendor-neutral OTLP export to cloud or self-hosted backends without vendor SDK lock-in using `${CLAUDE_PLUGIN_ROOT}/skills/otel-cloud-backends/SKILL.md`.

## Procedural Checklist
- [ ] **1. Keep Application Code Pure OTLP**: Export traces, metrics, and logs from application SDKs strictly to local/cluster OTLP (`:4317` gRPC or `:4318` HTTP); remove side-by-side classic vendor SDKs (`opencensus-ext-azure`, classic App Insights, `aws-xray-sdk`).
- [ ] **2. Select Target Collector Exporter & Auth Extension**:
  - **Grafana LGTM**: `otlphttp` -> Loki 3.x (`/otlp`) & Mimir (`/otlp`), `otlp` -> Tempo (`:4317`) with `${env:TOKEN}` or mTLS.
  - **Azure Monitor**: `extensions.azureauth` (`workload_identity: {}`) + `exporters.azuremonitor` (`auth: { authenticator: azureauth }`, `connection_string: ${env:APPLICATIONINSIGHTS_CONNECTION_STRING}`) + `service.extensions: [azureauth]` (never `aad_auth`).
  - **AWS ADOT / AMP**: `extensions.sigv4auth` + `prometheusremotewrite` / `awsxray` / `awsemf` via EKS Pod Identity or IRSA.
  - **Google Cloud**: `extensions.googleclientauth` + `otlp` -> `telemetry.googleapis.com:443` via GKE Workload Identity.
  - **ClickHouse**: `clickhouse` exporter with ZSTD compression and explicit `7d`-`30d` table TTLs.
- [ ] **3. Harden Queues & Retries**: Enable `retry_on_failure` and `sending_queue` on every remote exporter (`OCOL-006`).
- [ ] **4. Validate Collector Manifest**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_config.py" <collector-config.yaml>
  ```
