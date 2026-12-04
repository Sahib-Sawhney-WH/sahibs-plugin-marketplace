---
description: "Generate Google SRE multi-window, multi-burn-rate PrometheusRule SLO alerts and Collector self-monitoring rules"
---

# `/otel:slo` - Multi-Window Burn-Rate SLO Alerts

Generate error-budget burn-rate alerts (`14.4x` 1h/5m page, `6x` 6h/30m page, `1x` 3d/6h ticket) and Collector drop alerts using `skills/otel-sre-slos-and-dashboards/SKILL.md`:

```bash
python "${CLAUDE_PLUGIN_ROOT}/skills/otel-sre-slos-and-dashboards/scripts/generate_slo_alerts.py" --service <service-name> --slo 99.9 --metric-type http --emit-dir ./monitoring
python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_config.py" ./monitoring
```
