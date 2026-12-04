---
description: "Bootstrap structured JSON logging, singleton OpenTelemetry SDK providers, BatchSpanProcessor, and graceful SIGTERM shutdown for Python, .NET, TypeScript, Go, or Java"
---

# `/otel:init` - Bootstrap OpenTelemetry & Structured Logging

Initialize production-ready structured logging and OpenTelemetry tracing/metrics using `skills/otel-logging-best-practices/SKILL.md` and `skills/otel-sdk-instrumentation/SKILL.md`.

## Workflow
1. Detect runtime (`Python`, `.NET`, `TypeScript/Node.js`, `Go`, or `Java`) and entrypoint (`FastAPI` lifespan, `ASP.NET` `Program.cs`, Express/Fastify, Go `main`).
2. Configure single-line JSON structured logging with `trace_id`, `span_id`, `service.name`, `deployment.environment.name` (`SemConv v1.29+`), and automatic PII/secret redaction.
3. Configure singleton `TracerProvider` and `MeterProvider` with `BatchSpanProcessor` + OTLP export and graceful `shutdown()` on `SIGTERM`.
4. Verify generated files with `python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" <target>`.
