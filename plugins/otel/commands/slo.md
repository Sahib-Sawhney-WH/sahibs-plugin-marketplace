---
description: "Generate Google SRE multi-window, multi-burn-rate PrometheusRule SLO alerts and Collector self-monitoring rules"
---

# `/otel:slo` - Multi-Window Burn-Rate SLO Alerts

Generate verified Google SRE multi-window, multi-burn-rate `PrometheusRule` manifests and Collector self-health alerts using `${CLAUDE_PLUGIN_ROOT}/skills/otel-sre-slos-and-dashboards/SKILL.md`.

## Procedural Checklist
- [ ] **1. Select Service, Target SLO & Signal Type**:
  - Choose `--service <name>`, `--slo` (`99.0`..`99.99`), `--metric-type` (`http`, `grpc`, `workflow`, or `genai`), and `--service-label` (`job` by default, or `service_name` when resource promotion is active).
- [ ] **2. Generate Multi-Burn-Rate `PrometheusRule` Manifest**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-sre-slos-and-dashboards/scripts/generate_slo_alerts.py" --service <service-name> --slo 99.9 --metric-type http --emit-dir ./monitoring
  ```
- [ ] **3. Review Burn Windows & Collector Drop Rules**:
  - Confirm `14.4x` (`1h`/`5m`, `for: 2m`, page), `6x` (`6h`/`30m`, `for: 5m`, page), `1x` (`3d`/`6h`, `for: 15m`, ticket), and `OTelCollectorDroppingTelemetry` (`otelcol_processor_refused_spans` / `otelcol_exporter_*_failed_*`) rules match cluster runbook URLs.
- [ ] **4. Validate Alert Manifests (`OSRE-001`)**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_config.py" ./monitoring
  ```
