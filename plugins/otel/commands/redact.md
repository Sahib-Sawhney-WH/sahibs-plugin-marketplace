---
description: "Add defense-in-depth PII, credential, and header redaction across application log processors and OpenTelemetry Collector OTTL transforms"
---

# `/otel:redact` - Defense-in-Depth PII & Secret Scrubbing

Eliminate credential, header, and PII leaks across both application SDKs and Collector pipelines using `${CLAUDE_PLUGIN_ROOT}/skills/otel-logging-best-practices/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/otel-collector-and-pipelines/SKILL.md`.

## Procedural Checklist
- [ ] **1. Audit Code & Collector Configs for Secret Leaks (`OLOG-006`, `OTEL-LOG-002`, `OCOL-004`)**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" .
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_config.py" .
  ```
- [ ] **2. Add SDK-Layer Redaction & Payload Caps**:
  - Scrub `password`, `passwd`, `secret`, `token`, `api_key`, `authorization`, `cookie`, `set-cookie`, `private_key`, `client_secret`, `connection_string`, `Bearer <jwt>`, and `sk-*` keys in `structlog` processors, `pino` `redact.paths`, or .NET `Microsoft.Extensions.Compliance.Redaction`, and cap string previews (`<= 2 KB`).
- [ ] **3. Disable Raw GenAI Prompt Capture by Default**:
  - Set `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false` in production unless explicitly scrubbed downstream.
- [ ] **4. Add Collector OTTL `transform/redact` Safety Net**:
  - Delete `http.request.header.authorization` / `cookie`, mask query-string secrets in `url.full`, scrub `Bearer` tokens in log `body`, and move exporter credentials to `${env:VAR}`.
- [ ] **5. Re-Run Validators**: Verify zero `OLOG-006`, `OTEL-LOG-002`, or `OCOL-004` findings remain.
