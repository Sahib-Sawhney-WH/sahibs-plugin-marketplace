---
name: otel-shared
description: "Shared OpenTelemetry Semantic Conventions (v1.29+ & GenAI), polyglot SDK versions, and OLOG/OTEL/OCOL/OSRE validator rule catalogs referenced by sibling otel skills."
disable-model-invocation: true
user-invocable: false
---

# Shared OpenTelemetry & Logging Reference Assets

Internal support library referenced by sibling `otel-*` skills (`../otel-shared/...`):

- [semconv-v1-29-and-genai.md](./references/semconv-v1-29-and-genai.md) - Stable OpenTelemetry `SemConv v1.29+` migration matrix (`http.*`, `server.*`, `url.*`, `db.*`, `messaging.*`, `deployment.environment.name`) plus `gen_ai.*` and OpenInference agent span attributes.
- [semconv-version-matrix-and-forbidden-attributes.md](./references/semconv-version-matrix-and-forbidden-attributes.md) - Complete `SemConv v1.29+` vs retired attribute matrix, forbidden legacy APIs/exporters, polyglot SDK v1/v2 signal stability, and Collector component maturity table.
- [error-codes-and-anti-patterns.md](./references/error-codes-and-anti-patterns.md) - Complete `OLOG-*`, `OTEL-*`, `OCOL-*`, and `OSRE-*` rule catalog enforced by `validate_otel_code.py` and `validate_otel_config.py`.
