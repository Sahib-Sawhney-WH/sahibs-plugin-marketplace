# Polyglot Production Structured Logging Blueprints

Drop-in setups that emit single-line JSON with `trace_id`, `span_id`, `contextvars` / scoped fields, and automatic secret redaction.

---

## 1. Python (`structlog` + stdlib `logging` Bridge + Redaction + OTel Trace Context)

Bridges both `structlog.get_logger()` **and** third-party stdlib `logging.getLogger(...)` libraries (`uvicorn`, `httpx`, `sqlalchemy`, `dapr`) into one unified JSON stream with `trace_id`/`span_id` and secret scrubbing:

```python
from __future__ import annotations

import logging
import os
import re
import sys
from typing import Any, MutableMapping

import structlog
from opentelemetry import trace

SENSITIVE_KEYS = frozenset({
    "password", "passwd", "secret", "token", "access_token", "refresh_token",
    "api_key", "apikey", "authorization", "cookie", "set-cookie",
    "client_secret", "private_key", "connection_string",
})
BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
MAX_STR_LEN = 2048


def _scrub_value(key: str, value: Any) -> Any:
    if key.lower() in SENSITIVE_KEYS:
        return "[REDACTED]"
    if isinstance(value, str):
        cleaned = BEARER_RE.sub("Bearer [REDACTED]", value)
        return cleaned if len(cleaned) <= MAX_STR_LEN else f"{cleaned[:MAX_STR_LEN]}...[truncated]"
    if isinstance(value, dict):
        return {str(k): _scrub_value(str(k), v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        capped = list(value[:50])
        return [_scrub_value(key, item) for item in capped]
    return value


def redact_and_cap_processor(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    for k in list(event_dict.keys()):
        if k not in ("event", "timestamp", "level", "logger", "exception"):
            event_dict[k] = _scrub_value(k, event_dict[k])
    return event_dict


def inject_otel_context(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if ctx and ctx.is_valid:
        event_dict["trace_id"] = f"{ctx.trace_id:032x}"
        event_dict["span_id"] = f"{ctx.span_id:016x}"
    event_dict.setdefault("service.name", os.getenv("OTEL_SERVICE_NAME", "app"))
    event_dict.setdefault("deployment.environment.name", os.getenv("DEPLOYMENT_ENV", "production"))
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        inject_otel_context,
        redact_and_cap_processor,
    ]
    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.dict_tracebacks,
            structlog.processors.JSONRenderer(),
        ],
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())

    # Silence noisy health-probe / transport chatty loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
```

### FastAPI Correlation & Single-Boundary Error Middleware

```python
import time
import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

log = structlog.get_logger(__name__)
SKIP_LOG_PATHS = frozenset({"/healthz", "/readyz", "/livez", "/metrics"})


def install_logging_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def correlation_middleware(request: Request, call_next):
        structlog.contextvars.clear_contextvars()
        req_id = request.headers.get("x-request-id") or request.headers.get("traceparent", "")
        structlog.contextvars.bind_contextvars(
            http_method=request.method,
            url_path=request.url.path,
            request_id=req_id,
        )
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            # Single boundary log with full structured JSON traceback!
            log.exception("http.request.unhandled_error")
            return JSONResponse({"error": "internal_server_error"}, status_code=500)

        if request.url.path not in SKIP_LOG_PATHS:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            log.info(
                "http.request.completed",
                status_code=response.status_code,
                duration_ms=duration_ms,
            )
        return response
```

---

## 2. .NET 8 / 9 / 10 (`[LoggerMessage]` Source Generator + OpenTelemetry Logs)

Compile-time `[LoggerMessage]` avoids boxing, enforces structured templates (`CA2254`-clean), and exports `TraceId`/`SpanId` automatically via `IncludeFormattedMessage` + `IncludeScopes`:

```csharp
using Microsoft.Extensions.Logging;
using OpenTelemetry.Logs;
using OpenTelemetry.Resources;

// Program.cs
builder.Logging.ClearProviders();
builder.Logging.AddJsonConsole(o =>
{
    o.IncludeScopes = true;
    o.TimestampFormat = "yyyy-MM-ddTHH:mm:ss.fffZ";
    o.UseUtcTimestamp = true;
});
builder.Logging.AddOpenTelemetry(o =>
{
    o.SetResourceBuilder(ResourceBuilder.CreateDefault().AddService("orders-api"));
    o.IncludeFormattedMessage = true;
    o.IncludeScopes = true;
    o.AddOtlpExporter();
});

// High-performance structured log definitions
public static partial class OrderLogs
{
    [LoggerMessage(EventId = 1001, Level = LogLevel.Information, Message = "Order {OrderId} reserved in {DurationMs}ms")]
    public static partial void OrderReserved(this ILogger logger, string orderId, double durationMs);

    [LoggerMessage(EventId = 1002, Level = LogLevel.Error, Message = "Order {OrderId} payment settlement failed")]
    public static partial void PaymentFailed(this ILogger logger, Exception ex, string orderId);
}
```

---

## 3. TypeScript / Node.js (`pino` + Redaction + Active Span Mixin)

```typescript
import pino from "pino";
import { trace } from "@opentelemetry/api";

export const logger = pino({
  level: process.env.LOG_LEVEL ?? "info",
  redact: {
    paths: [
      "req.headers.authorization",
      "req.headers.cookie",
      "*.password",
      "*.apiKey",
      "*.token",
      "*.secret",
    ],
    censor: "[REDACTED]",
  },
  mixin() {
    const spanCtx = trace.getActiveSpan()?.spanContext();
    return spanCtx
      ? { trace_id: spanCtx.traceId, span_id: spanCtx.spanId }
      : {};
  },
});

// Usage: object FIRST, static message template SECOND!
logger.info({ orderId: "ord_123", amountUsd: 49.99 }, "order.charged");
```

---

## 4. Go (`log/slog` JSONHandler + Trace Context Extractor)

```go
package observability

import (
	"context"
	"log/slog"
	"os"

	"go.opentelemetry.io/otel/trace"
)

type TraceHandler struct{ slog.Handler }

func (h TraceHandler) Handle(ctx context.Context, r slog.Record) error {
	if sc := trace.SpanFromContext(ctx).SpanContext(); sc.IsValid() {
		r.AddAttrs(
			slog.String("trace_id", sc.TraceID().String()),
			slog.String("span_id", sc.SpanID().String()),
		)
	}
	return h.Handler.Handle(ctx, r)
}

func InitLogger() *slog.Logger {
	base := slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{Level: slog.LevelInfo})
	l := slog.New(TraceHandler{Handler: base})
	slog.SetDefault(l)
	return l
}
```
