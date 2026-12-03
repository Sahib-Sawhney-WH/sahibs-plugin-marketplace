# GitHub Copilot Instructions - OpenTelemetry, Structured Logging & SRE

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md), and consult [`skills/`](../skills/) when authoring logging, OpenTelemetry instrumentation, Collector pipelines, or SRE alerts:

- **Logging**: Use static message templates with structured key-value fields (never `print()` in services or `f"..."` / `$"..."` log interpolation), attach `exc_info=True` on handled exceptions, avoid duplicate log-and-rethrow, redact secrets/PII, and guard workflow replay logs.
- **OpenTelemetry**: Use singleton providers with `BatchSpanProcessor` + `shutdown()`, `SemConv v1.29+` and `gen_ai.*` attributes, and keep high-cardinality IDs (`user_id`, `request_id`, `trace_id`) out of metric attributes.
- **Collector & SRE**: Order Collector processors `memory_limiter` -> transforms -> `tail_sampling` -> `batch`, use `${env:VAR}` secrets, and prefer multi-window burn-rate SLO `PrometheusRule` alerts.
