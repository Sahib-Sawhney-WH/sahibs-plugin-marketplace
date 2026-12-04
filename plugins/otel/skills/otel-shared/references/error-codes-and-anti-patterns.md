# Logging, OpenTelemetry SDK, Collector & SRE Rule Catalog

Reference codes emitted by `validate_otel_code.py`, `validate_otel_config.py`, and `hooks/post-edit-guardrail.mjs`.

## 1. Application Logging Rules (`OLOG-*`, `OTEL-LOG-*`)

| Code | Severity | Anti-Pattern Detected | Production Failure Mode | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `OLOG-001` | `WARNING` | `print(...)` / `Console.WriteLine(...)` in service modules | Bypasses JSON formatters, drops severity/`trace_id`, corrupts MCP `stdio` streams | Use structured `logger` / `ILogger<T>` / `pino` / `slog` |
| `OLOG-002` | `WARNING` | Dynamic f-string / `+` / TS template literal inside log message | Every log line hashes to a unique template in Loki/Datadog | Pass static message + structured fields (`extra={...}`, `structlog` kwargs, `pino` object first) |
| `OLOG-003` | `CRITICAL` | `logger.error(...)` in `except` without `exc_info=True` or `raise` | Permanently discards the Python stack trace on handled failures | Use `logger.exception("...")` or `logger.error("...", exc_info=True)` |
| `OLOG-004` | `WARNING` | `logger.exception(...)` followed immediately by `raise` in same `except` | Emits 3-6 duplicate stack traces across call layers and skews error SLOs | Call `span.record_exception(exc)` + `raise`, and log once at the top boundary |
| `OLOG-005` | `CRITICAL` | Silent `except Exception: pass` / bare `except: pass` | Hides production outages and data corruption with zero telemetry | Re-raise, return a typed error, or log with `exc_info=True` |
| `OLOG-006` | `CRITICAL` | Credential/token/secret/auth header passed into a log call | Leaks `api_key`, `password`, `Authorization`, `Cookie`, or connection strings into log stores | Strip sensitive keys and attach a redacting log processor/filter |
| `OLOG-007` | `WARNING` | `INFO` log inside a `for`/`while` loop or `/healthz`/`/readyz` route | Generates millions of lines/hour, saturates containerd buffers, spikes ingestion costs | Emit one post-loop summary log/counter or downgrade to `DEBUG` |
| `OLOG-008` | `WARNING` | Module-level `logging.basicConfig(...)` outside `__main__` | Hijacks root logger handlers when the module is imported | Configure logging once in entrypoint startup; libraries use `getLogger(__name__)` |
| `OLOG-009` | `WARNING` | Unguarded `logger.*` inside a deterministic workflow orchestrator | Re-emits historical logs on every replay checkpoint (`N^2` log storm) | Guard with `if not ctx.is_replaying:` or use runtime replay-safe logger |
| `OTEL-LOG-001` | `WARNING` | C# string interpolation `$"..."` / `+` inside `ILogger` (`CA2254`) | Destroys structured `{PropertyName}` capture and message-template grouping in OTel / App Insights | Use `_logger.LogInformation("Order {OrderId}", orderId)` or `[LoggerMessage]` |
| `OTEL-LOG-002` | `CRITICAL` | TS/Node.js string-interpolated `console.*` / `logger.*` with PII/secrets | Ships raw `req.headers.authorization`, tokens, secrets, or PII into stdout/OTLP logs, bypassing key redaction | Remove sensitive interpolations and configure `pino` `redact.paths` + OTTL scrubbing |

## 2. OpenTelemetry SDK, Span & Metric Rules (`OTEL-*`)

| Code | Severity | Anti-Pattern Detected | Production Failure Mode | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `OTEL-001` | `CRITICAL` | `SimpleSpanProcessor` paired with `OTLPSpanExporter` / `OTLPTraceExporter` | Performs synchronous network I/O on every `span.end()`, stalling request latency | Use `BatchSpanProcessor(OTLPSpanExporter(...))` |
| `OTEL-002` | `CRITICAL` | `TracerProvider()` / `MeterProvider()` instantiated inside request/task fn | Leaks background threads/gRPC channels and fragments metrics | Instantiate once at process startup and call `trace.get_tracer(__name__)` |
| `OTEL-003` | `CRITICAL` | High-cardinality key (`user_id`, `request_id`, `trace_id`, `email`, `url.full`) in metric `.add()`/`.record()` | Explodes active time-series count in Prometheus/Mimir and OOMs scrapers | Move high-cardinality IDs to span/log attributes and link metrics via Exemplars |
| `OTEL-004` | `WARNING` | Retired `SemConv` attribute (`http.method`, `http.status_code`, `net.peer.name`, `db.statement`, `gen_ai.system`) | Splits dashboards and Collector rules across legacy vs `v1.29+` schemas | Migrate to `SemConv v1.29+` (`http.request.method`, `server.address`, `db.query.text`, `gen_ai.provider.name`) |
| `OTEL-005` | `WARNING` | `TracerProvider` / `MeterProvider` configured without `shutdown()` / `force_flush()` | Drops the final batch of crash/shutdown spans and metrics on `SIGTERM` | Call `provider.shutdown()` inside FastAPI lifespan / `atexit` / `IHost` shutdown |
| `OTEL-SDK-002` | `WARNING` | TS/Node.js `new NodeSDK` / `BasicTracerProvider` in request handler or prod `SimpleSpanProcessor` | Leaks batch timers/sockets per request or blocks the Node.js event loop | Initialize `NodeSDK` once at startup with `BatchSpanProcessor` |
| `OTEL-SPAN-001` | `CRITICAL` | High-cardinality span/activity name (`startSpan(\`GET /users/${id}\`)`, `StartActivity($"User {id}")`) | Explodes trace index cardinality, breaks span grouping, and OOMs `spanmetrics` | Use static templates (`"GET /users/{id}"`) and pass IDs via `setAttribute` / `SetTag` |
| `OTEL-SPAN-002` | `WARNING` / `CRITICAL` | C# `Activity.AddException`/`RecordException` without `ActivityStatusCode.Error`, or silent `catch` swallow | Marks failed traces as healthy `Unset` status or hides exceptions completely | Call `activity?.SetStatus(ActivityStatusCode.Error, ex.Message)` and rethrow or log |

## 3. Collector & SRE Rules (`OCOL-*`, `OSRE-*`)

| Code | Severity | Anti-Pattern Detected | Fix |
| :--- | :--- | :--- | :--- |
| `OCOL-001` | `CRITICAL` | Undeclared pipeline/authenticator component, removed `logging` exporter, or invalid `azuremonitor.aad_auth` | Declare component in top-level section, use `debug` exporter, and wire `extensions.azureauth` + `service.extensions` |
| `OCOL-002` | `WARNING` | Pipeline omits `memory_limiter` or places another processor before it | Put `memory_limiter` as the **first** processor in every pipeline |
| `OCOL-003` | `WARNING` | Pipeline omits `batch` or places `batch` before `tail_sampling` | Place `tail_sampling` **before** `batch`, and `batch` **last** |
| `OCOL-004` | `CRITICAL` | Inline plaintext API key, token, or connection string in Collector `exporters.*` | Replace literal secret with `${env:OTEL_EXPORTER_API_KEY}` or `${file:...}` |
| `OCOL-005` | `WARNING` / `CRITICAL` | Orphaned receiver/processor/exporter or half-wired `connector` | Wire into `service.pipelines.*` (both sides for connectors) or remove dead block |
| `OCOL-006` | `WARNING` | Remote exporter omits `retry_on_failure` / `sending_queue` | Configure `retry_on_failure.enabled: true` and bounded `sending_queue` |
| `OSRE-001` | `WARNING` | `PrometheusRule` alert missing `for:`, `labels.severity`, or `annotations.summary` | Add `for: 5m` (or multi-window burn-rate), `severity`, and actionable `summary` |
