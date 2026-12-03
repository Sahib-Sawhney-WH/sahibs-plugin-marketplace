---
name: otel-cloud-backends
description: "Connect OpenTelemetry SDKs and Collectors vendor-neutrally to Grafana LGTM (Loki/Tempo/Mimir), Azure Monitor / Application Insights, AWS CloudWatch / X-Ray / AMP, Google Cloud Telemetry, and ClickHouse."
---

# Cloud & Open-Source OTLP Backend Integration

Keep application instrumentation **100% vendor-neutral OTLP** and configure cloud-specific authentication and endpoints exclusively inside the OpenTelemetry Collector or exporter configuration.

---

## Cloud & Open-Source Backend Matrix

| Target Stack | Collector Exporter | Keyless Auth Mechanism | Critical Gotcha to Avoid |
| :--- | :--- | :--- | :--- |
| **Grafana LGTM (Loki, Grafana, Tempo, Mimir)** | `otlphttp` (`/otlp` on Loki 3.x & Mimir, `otlp` `:4317` on Tempo) | BasicAuth / Bearer `${env:TOKEN}` or cluster mTLS | Enable native OTLP ingestion on Loki 3.x (`/otlp/v1/logs`) instead of legacy `loki` exporter label explosion |
| **Azure Monitor / Application Insights** | `azuremonitor` (`otelcol-contrib`) or `azure-monitor-opentelemetry` distro | Entra Workload Identity (`aad_auth.type: workload_identity`) | Never install legacy `opencensus-ext-azure` or classic App Insights SDK alongside OTel (doubles ingestion billing and breaks parent spans) |
| **AWS (X-Ray, CloudWatch Logs/EMF, AMP)** | AWS Distro for OTel (`ADOT`) `awsxray` + `awsemf` + `prometheusremotewrite` (`sigv4auth`) | EKS Pod Identity / IRSA / ECS Task IAM Role | Configure `sigv4auth` extension on `prometheusremotewrite` for Amazon Managed Service for Prometheus (AMP) |
| **Google Cloud (Cloud Trace, Cloud Logging, GMP)** | `otlp` -> `telemetry.googleapis.com:443` (`googleclientauth` extension) | GKE Workload Identity / Cloud Run Service Account | Prefer GCP's native OTLP endpoint (`telemetry.googleapis.com`) with `googleclientauth` over legacy `googlecloud` exporter where supported |
| **ClickHouse / HyperDX / SigNoz / Jaeger** | `clickhouse` or standard `otlp` | Env-injected DB user / token | Set explicit TTL (`7d`-`30d`) and ZSTD compression on ClickHouse trace/log tables |
