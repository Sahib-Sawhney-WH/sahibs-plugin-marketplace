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
| **Azure Monitor / Application Insights** | `azuremonitor` (`otelcol-contrib`) or `azure-monitor-opentelemetry` distro | Entra Workload Identity via `azureauth` extension (`auth.authenticator: azureauth`) | Never use hallucinated `aad_auth` keys on `azuremonitor`, and never run classic App Insights / `opencensus-ext-azure` alongside OTel |
| **AWS (X-Ray, CloudWatch Logs/EMF, AMP)** | AWS Distro for OTel (`ADOT`) `awsxray` + `awsemf` + `prometheusremotewrite` (`sigv4auth`) | EKS Pod Identity / IRSA / ECS Task IAM Role | Configure `sigv4auth` extension on `prometheusremotewrite` for Amazon Managed Service for Prometheus (AMP) |
| **Google Cloud (Cloud Trace, Cloud Logging, GMP)** | `otlp` -> `telemetry.googleapis.com:443` (`googleclientauth` extension) | GKE Workload Identity / Cloud Run Service Account | Prefer GCP's native OTLP endpoint (`telemetry.googleapis.com`) with `googleclientauth` over legacy `googlecloud` exporter where supported |
| **ClickHouse / HyperDX / SigNoz / Jaeger** | `clickhouse` or standard `otlp` | Env-injected DB user / token | Set explicit TTL (`7d`-`30d`) and ZSTD compression on ClickHouse trace/log tables |

---

## Keyless Collector Authentication Blueprints

### 1. Azure Monitor / Application Insights (`azuremonitorexporter` + `azureauthextension`)

Configure Microsoft Entra Workload Identity (AKS) or Managed Identity (Container Apps / VMs) via the `azureauth` extension wired into `exporters.azuremonitor.auth.authenticator` and `service.extensions` (never place `aad_auth` directly inside `exporters.azuremonitor`):

```yaml
extensions:
  azureauth:
    workload_identity: {} # or managed_identity: { client_id: ... }

exporters:
  azuremonitor:
    connection_string: ${env:APPLICATIONINSIGHTS_CONNECTION_STRING}
    auth:
      authenticator: azureauth
    sending_queue:
      enabled: true
      num_consumers: 10
      queue_size: 5000

service:
  extensions: [azureauth]
  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [azuremonitor]
    metrics:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [azuremonitor]
    logs:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [azuremonitor]
```

### 2. AWS AMP & X-Ray (`sigv4auth` Extension)

```yaml
extensions:
  sigv4auth:
    region: ${env:AWS_REGION}
    service: aps

exporters:
  prometheusremotewrite/amp:
    endpoint: ${env:AMP_REMOTE_WRITE_ENDPOINT}
    auth:
      authenticator: sigv4auth
  awsxray:
    region: ${env:AWS_REGION}

service:
  extensions: [sigv4auth]
```

### 3. Google Cloud Native OTLP (`googleclientauth` Extension)

```yaml
extensions:
  googleclientauth:
    project: ${env:GOOGLE_CLOUD_PROJECT}

exporters:
  otlp/gcp:
    endpoint: telemetry.googleapis.com:443
    auth:
      authenticator: googleclientauth
    retry_on_failure:
      enabled: true
    sending_queue:
      enabled: true

service:
  extensions: [googleclientauth]
```
