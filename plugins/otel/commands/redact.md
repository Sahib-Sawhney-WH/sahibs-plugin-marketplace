---
description: "Add defense-in-depth PII, credential, and header redaction across application log processors and OpenTelemetry Collector OTTL transforms"
---

# `/otel:redact` - Defense-in-Depth PII & Secret Scrubbing

Eliminate credential and PII leaks at both the application SDK layer and the Collector layer:
1. Application layer (`skills/otel-logging-best-practices/references/polyglot-structured-logging.md`): Scrub `password`, `secret`, `token`, `api_key`, `authorization`, `cookie`, `Bearer ...` tokens, and cap payload sizes (`<= 2 KB`).
2. Collector layer (`skills/otel-collector-and-pipelines/references/collector-production-blueprints.md`): Add `transform/redact` OTTL statements deleting sensitive HTTP headers and masking query-string/body secrets before export.
3. Verify zero `OLOG-006` or `OCOL-004` findings.
