---
description: "Bootstrap structured JSON logging, singleton OpenTelemetry SDK providers, BatchSpanProcessor, and graceful SIGTERM shutdown for Python, .NET, TypeScript, Go, or Java"
---

# `/otel:init` - Bootstrap OpenTelemetry & Structured Logging

Initialize production-grade structured JSON logging and OpenTelemetry tracing/metrics/logs using `${CLAUDE_PLUGIN_ROOT}/skills/otel-logging-best-practices/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/otel-sdk-instrumentation/SKILL.md`.

## Procedural Checklist
- [ ] **1. Detect Runtime & Entrypoint**: Identify service language (`Python` FastAPI/worker, `.NET` `Program.cs`, `TypeScript/Node.js` `--import`, `Go` `main.go`, or `Java` Spring/agent) and existing telemetry packages.
- [ ] **2. Configure Unified `Resource` (`SemConv v1.29+`)**:
  - Set `service.name`, `service.version`, `service.namespace`, and `deployment.environment.name` (never retired `deployment.environment`).
- [ ] **3. Bootstrap Structured JSON Logging + Redaction**:
  - Emit single-line JSON to `stdout`/`stderr` (`structlog`, `[LoggerMessage]` + `AddJsonConsole`, `pino`, `slog.JSONHandler`, `SLF4J`) with `trace_id`, `span_id`, and automatic secret/header redaction.
- [ ] **4. Wire Singleton OTel Providers & Shutdown (`OTEL-001`, `OTEL-002`, `OTEL-005`, `OTEL-SDK-002`)**:
  - Initialize `TracerProvider` (`BatchSpanProcessor` + OTLP exporter), `MeterProvider` (`PeriodicExportingMetricReader`), W3C `tracecontext,baggage` propagators, and `SIGTERM` / lifespan `shutdown()`.
- [ ] **5. Verify Clean Static Audit**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" <target>
  ```
