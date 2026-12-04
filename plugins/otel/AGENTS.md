# AGENTS.md - OpenTelemetry, Structured Logging & SRE Master Plugin

This plugin equips AI coding agents with production-grade engineering skills and live static guardrails for **OpenTelemetry (`SemConv v1.29+` & `GenAI`)**, **polyglot structured logging**, **trace-log-metric correlation**, **PII/secret redaction**, **OpenTelemetry Collector (`otelcol`) pipelines**, and **multi-window burn-rate SRE alerts** across **Python, .NET, TypeScript/Node.js, Go, Java, and Kubernetes**.

All skills follow the open [Agent Skills specification (`agentskills.io`)](https://agentskills.io) with progressive disclosure.

## Skill Routing Table

| Skill | When to Activate |
| :--- | :--- |
| [`skills/otel-logging-best-practices`](./skills/otel-logging-best-practices/SKILL.md) | Configuring or reviewing logging in Python (`structlog`/stdlib), .NET (`ILogger<T>`/`[LoggerMessage]`), TypeScript (`pino`), Go (`slog`), or Java (`SLF4J`), fixing f-string/interpolated logs, missing `exc_info`, log-and-rethrow duplication, `trace_id`/`span_id` injection, workflow replay log storms, or PII/secret redaction. |
| [`skills/otel-sdk-instrumentation`](./skills/otel-sdk-instrumentation/SKILL.md) | Initializing OpenTelemetry `TracerProvider`, `MeterProvider`, and `LoggerProvider`, `BatchSpanProcessor`, W3C `tracecontext`/`baggage` propagation across HTTP/gRPC/queues/async threads, and graceful `SIGTERM` `shutdown()`. |
| [`skills/otel-metrics-and-cardinality`](./skills/otel-metrics-and-cardinality/SKILL.md) | Designing Counters, UpDownCounters, Histograms, and Gauges, preventing high-cardinality label explosions (`user_id`, `request_id`, raw URLs), and wiring Exemplars from histograms to traces. |
| [`skills/otel-genai-and-agents`](./skills/otel-genai-and-agents/SKILL.md) | Instrumenting LLM calls, RAG pipelines, MCP servers, and durable AI agents with `gen_ai.*` Semantic Conventions and OpenInference spans, token/cost histograms, and opt-in redacted prompt capture. |
| [`skills/otel-collector-and-pipelines`](./skills/otel-collector-and-pipelines/SKILL.md) | Authoring or debugging OpenTelemetry Collector (`otelcol-contrib`) configs, Kubernetes Operator `OpenTelemetryCollector` / `Instrumentation` CRDs, `memory_limiter` -> OTTL -> `tail_sampling` -> `batch` ordering, and exporter resilience. |
| [`skills/otel-sre-slos-and-dashboards`](./skills/otel-sre-slos-and-dashboards/SKILL.md) | Generating Google SRE multi-window, multi-burn-rate `PrometheusRule` alerts (`skills/otel-sre-slos-and-dashboards/scripts/generate_slo_alerts.py`), Collector health alerts, and Grafana `Traces <-> Logs <-> Metrics` correlation dashboards. |
| [`skills/otel-cloud-backends`](./skills/otel-cloud-backends/SKILL.md) | Routing OTLP telemetry vendor-neutrally to Grafana LGTM (Loki/Tempo/Mimir), Azure Monitor / Application Insights, AWS CloudWatch / X-Ray / AMP, Google Cloud Trace / Logging / GMP, or ClickHouse/Jaeger. |
| [`skills/otel-review-and-validate`](./skills/otel-review-and-validate/SKILL.md) | Auditing application logging, OTel SDK usage, Collector YAML, and `PrometheusRule` manifests via `skills/otel-review-and-validate/scripts/validate_otel_code.py` and `skills/otel-review-and-validate/scripts/validate_otel_config.py`. |
| [`skills/otel-shared`](./skills/otel-shared/SKILL.md) | Shared `SemConv v1.29+` & `GenAI` attribute tables and validator rule catalogs (`../otel-shared/...`). Not directly user-invoked. |

## Non-Negotiable Logging & Observability Invariants

1. **Structured Key-Value Logs Only**: Never use `print()` / `Console.WriteLine()` in service code, and never interpolate dynamic variables into log message templates (`logger.info(f"Order {id}")` or `_logger.LogInformation($"Order {id}")`). Always emit static message templates with structured fields so log aggregators group messages cleanly.
2. **Exception Traceback & Single-Log Boundary Discipline**: Never log inside `except`/`catch` with `logger.error(f"{exc}")` omitting `exc_info=True` (destroys the stack trace), never swallow exceptions silently (`except Exception: pass`), and avoid logging-and-rethrowing at every call frame (record exceptions on the span via `span.record_exception(exc)` + `StatusCode.ERROR`, re-raise, and log once at the request/worker boundary).
3. **Zero Secrets, Raw PII, or Unbounded Payloads in Logs**: Redact `Authorization`, `Cookie`, `x-api-key`, `password`, `secret`, `token`, and connection strings before emission, cap body/payload previews, and keep `/healthz` and tight loops out of `INFO`.
4. **Singleton Providers, `BatchSpanProcessor` & Bounded Cardinality**: Instantiate `TracerProvider`/`MeterProvider` once per process, use `BatchSpanProcessor` with `shutdown()` on `SIGTERM`, use `SemConv v1.29+` attributes (`server.address`, `http.request.method`, `deployment.environment.name`), and never attach high-cardinality IDs (`user_id`, `request_id`, `trace_id`, `email`) to metric attributes (use trace attributes + metric Exemplars instead).
5. **Collector Pipeline Safety**: Every production Collector pipeline must put `memory_limiter` first, run `tail_sampling` before `batch`, reference env-var secrets (`${env:API_KEY}`), and configure `retry_on_failure` + `sending_queue`.
