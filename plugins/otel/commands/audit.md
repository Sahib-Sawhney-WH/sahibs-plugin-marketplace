---
description: "Audit application logging, OpenTelemetry SDK usage, metric cardinality, Collector YAML pipelines, and PrometheusRule manifests"
---

# `/otel:audit` - Full Observability & Logging Audit

Run static code and configuration validators from `skills/otel-review-and-validate/SKILL.md`:

```bash
python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" .
python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_config.py" .
```

Group findings into `CRITICAL` (blocks release: lost tracebacks, silent `except: pass`, leaked credentials, `SimpleSpanProcessor`, per-request providers, metric cardinality explosions, broken Collector pipelines) and `WARNING` (template interpolation, duplicate log-and-rethrow, retired SemConv, missing `memory_limiter` / `batch`), with exact file:line remediation.
