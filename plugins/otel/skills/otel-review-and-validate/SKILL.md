---
name: otel-review-and-validate
description: "Audit polyglot logging, OpenTelemetry SDK usage, metric cardinality, Collector YAML pipelines, and PrometheusRule manifests using validate_otel_code.py and validate_otel_config.py."
---

# OpenTelemetry & Structured Logging Audit & Validators

Run compiler-style static checks across application code (`Python`, `.NET`, `TypeScript/Node.js`, `Go`, `Java`) and observability infrastructure (`otel-collector.yaml`, Kubernetes `OpenTelemetryCollector` CRDs, and `PrometheusRule` alerts).

## References
- **Complete `OLOG-*`, `OTEL-*`, `OCOL-*`, and `OSRE-*` rule table**: [error-codes-and-anti-patterns.md](../otel-shared/references/error-codes-and-anti-patterns.md)
- **Stable `SemConv v1.29+` & `gen_ai.*` attributes**: [semconv-v1-29-and-genai.md](../otel-shared/references/semconv-v1-29-and-genai.md)
- **Version matrix & forbidden APIs/attributes**: [semconv-version-matrix-and-forbidden-attributes.md](../otel-shared/references/semconv-version-matrix-and-forbidden-attributes.md)

---

## Automated Validation Commands

```bash
# 1. Scan application source code for logging, exception, secret, SDK & cardinality anti-patterns
python "${CLAUDE_SKILL_DIR}/scripts/validate_otel_code.py" <src-path>

# 2. Scan OpenTelemetry Collector configs, Operator CRDs & PrometheusRule alerts
python "${CLAUDE_SKILL_DIR}/scripts/validate_otel_config.py" <config-or-k8s-dir>
```

## Review Severity Rubric
- **`CRITICAL` (Blocks Release)**: Lost stack traces on handled errors (`OLOG-003`), silent `except: pass` or C# silent `catch` swallow (`OLOG-005`, `OTEL-SPAN-002`), credential/token/PII leaks in logs (`OLOG-006`, `OTEL-LOG-002`), `SimpleSpanProcessor` on remote OTLP (`OTEL-001`), per-request `TracerProvider`/`MeterProvider` leaks (`OTEL-002`), high-cardinality metric labels (`OTEL-003`) or dynamic span/activity names (`OTEL-SPAN-001`), undeclared Collector pipeline/authenticator components or invalid `azuremonitor.aad_auth` (`OCOL-001`), or inline Collector secrets (`OCOL-004`).
- **`WARNING` (Fix Before Merge)**: Unstructured `print()`/`Console.WriteLine()` (`OLOG-001`), dynamic f-string/template-literal/`$"..."` C# `ILogger` interpolation (`OLOG-002`, `OTEL-LOG-001`), duplicate log-and-rethrow (`OLOG-004`), hot-loop/`/healthz` `INFO` spam (`OLOG-007`), library `basicConfig()` (`OLOG-008`), workflow replay log storms (`OLOG-009`), TS in-handler `new NodeSDK`/`BasicTracerProvider` or prod `SimpleSpanProcessor` (`OTEL-SDK-002`), C# `Activity.AddException` missing `ActivityStatusCode.Error` (`OTEL-SPAN-002`), retired `SemConv` attributes (`OTEL-004`), missing `shutdown()` (`OTEL-005`), missing/misordered `memory_limiter` or `tail_sampling`/`batch` (`OCOL-002/003`), dead Collector components (`OCOL-005`), missing exporter retry/queue (`OCOL-006`), or incomplete `PrometheusRule` metadata (`OSRE-001`).
