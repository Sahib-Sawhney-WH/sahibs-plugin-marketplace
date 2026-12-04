# GEMINI.md - OpenTelemetry, Structured Logging & SRE Extension

You have access to the **OpenTelemetry, Structured Logging & SRE Master Plugin** (`otel` `v1.0.1`), covering **OpenTelemetry (`SemConv v1.29+` & `GenAI`)**, **polyglot structured logging**, **trace-log correlation**, **Collector pipelines**, and **burn-rate SLOs** across Python, .NET, TypeScript, Go, Java, and Kubernetes.

## Core Guardrails
1. **Structured Logging**: Never use `print()` in services or dynamic f-string/`$""` interpolation in log templates (`OLOG-001`, `OLOG-002`). Pass structured fields and inject `trace_id`/`span_id` automatically.
2. **Exception & Secret Hygiene**: Never drop stack traces (`logger.error(f"{e}")` without `exc_info=True`), swallow exceptions (`except Exception: pass`), double-log via log-and-rethrow, or log credentials/tokens/headers (`OLOG-003`..`OLOG-006`).
3. **OpenTelemetry SDK & Metrics**: Use singleton `TracerProvider`/`MeterProvider` with `BatchSpanProcessor` and `shutdown()` (`OTEL-001`, `OTEL-002`, `OTEL-005`), `SemConv v1.29+` attributes (`OTEL-004`), and never pass `user_id`/`request_id`/`trace_id`/`email` into metric attributes (`OTEL-003`).
4. **Collector Pipelines**: Place `memory_limiter` first, run `tail_sampling` before `batch`, wire all declared components, and inject exporter credentials via `${env:VAR}` (`OCOL-001`..`OCOL-006`).
5. **Activate Specialized Skills**: Load the matching skill under `skills/` (`otel-logging-best-practices`, `otel-sdk-instrumentation`, `otel-metrics-and-cardinality`, `otel-genai-and-agents`, `otel-collector-and-pipelines`, `otel-sre-slos-and-dashboards`, `otel-cloud-backends`, `otel-review-and-validate`).
