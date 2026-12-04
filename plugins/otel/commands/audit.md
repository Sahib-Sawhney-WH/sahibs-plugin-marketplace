---
description: "Audit application logging, OpenTelemetry SDK usage, metric cardinality, Collector YAML pipelines, and PrometheusRule manifests"
---

# `/otel:audit` - Full Observability & Logging Audit

Execute a deterministic static audit across polyglot application code (`Python`, `.NET`, `TypeScript/Node.js`, `Go`, `Java`) and Collector/alert YAML using `${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/SKILL.md`.

## Procedural Checklist
- [ ] **1. Scan Application Code**: Run the code validator on the target path (`$ARGUMENTS` or `.`):
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" .
  ```
- [ ] **2. Scan Collector & Alert YAML**: Run the Collector, Operator CRD, and `PrometheusRule` validator:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_config.py" .
  ```
- [ ] **3. Triage `CRITICAL` Blockers**: Prioritize lost stack traces (`OLOG-003`), silent swallow (`OLOG-005`, `OTEL-SPAN-002`), secret/PII log leaks (`OLOG-006`, `OTEL-LOG-002`), `SimpleSpanProcessor` on OTLP (`OTEL-001`), per-request providers (`OTEL-002`), high-cardinality metrics/spans (`OTEL-003`, `OTEL-SPAN-001`), and broken/plaintext Collector configs (`OCOL-001`, `OCOL-004`).
- [ ] **4. Triage `WARNING` Hygiene Issues**: Address unstructured `print()`/`Console.WriteLine()` (`OLOG-001`), interpolated templates (`OLOG-002`, `OTEL-LOG-001`), per-handler `NodeSDK` (`OTEL-SDK-002`), retired `SemConv` keys (`OTEL-004`), missing `shutdown()` (`OTEL-005`), and `memory_limiter`/`batch` ordering (`OCOL-002`, `OCOL-003`).
- [ ] **5. Emit Actionable Report**: Group findings by severity with `file:line`, root cause, and exact drop-in fix.
