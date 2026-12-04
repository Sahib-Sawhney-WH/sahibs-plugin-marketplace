---
name: otel-logging-best-practices
description: "Configure production structured JSON logging across Python (structlog/stdlib), .NET (ILogger/LoggerMessage), TypeScript (pino), Go (slog), and Java (SLF4J) with automatic trace_id/span_id correlation, exception hygiene, PII redaction, and replay/volume safety."
---

# Structured Logging Best Practices & Trace Correlation

Eliminate unstructured log soup, lost stack traces, duplicate error storms, leaked credentials, and runaway ingestion bills across polyglot microservices, background workers, and durable workflows.

## Reference Blueprints
- **Copy-pasteable Python, .NET, TypeScript, Go & Java setups**: [polyglot-structured-logging.md](./references/polyglot-structured-logging.md)
- **Complete `OLOG-001..009` rule catalog**: [error-codes-and-anti-patterns.md](../otel-shared/references/error-codes-and-anti-patterns.md)

---

## The 10 Production Logging Rules

1. **Structured JSON Only (`OLOG-001`)**:
   - Emit single-line JSON to `stdout`/`stderr` in containers (never write local rolling log files inside ephemeral pods, and never call `print()` / `Console.WriteLine()` in service code).
   - Every log record must carry: `timestamp` (ISO-8601 UTC), `severity`/`level`, `message` (static template), `logger`, `service.name`, `deployment.environment.name`, `trace_id` (32-hex), and `span_id` (16-hex).

2. **Static Message Templates + Key-Value Fields (`OLOG-002`)**:
   - **Bad (Python)**: `logger.info(f"Charged order {order_id} for {amount} USD")` -> creates millions of distinct message strings that defeat log grouping.
   - **Good (`structlog`)**: `log.info("order.charged", order_id=order_id, amount_usd=amount)`
   - **Good (stdlib `logging`)**: `logger.info("Charged order %s", order_id, extra={"order_id": order_id, "amount_usd": amount})`
   - **Good (.NET `[LoggerMessage]`)**: `[LoggerMessage(Level = LogLevel.Information, Message = "Charged order {OrderId} for {AmountUsd} USD")] partial void LogOrderCharged(string orderId, decimal amountUsd);`

3. **Never Drop Stack Traces on Handled Exceptions (`OLOG-003`)**:
   - Inside `except Exception as exc:` when returning a fallback or HTTP error response, **always** pass `exc_info=True` (`logger.exception("payment.failed", order_id=oid)` or `logger.error("Payment failed", exc_info=True)`). Writing `logger.error(f"Payment failed: {exc}")` discards the traceback completely.

4. **Record on Span & Rethrow; Log Once at the Boundary (`OLOG-004`, `OLOG-005`)**:
   - Do **not** `logger.exception(...)` and then `raise` at repository -> service -> controller layers (3x-5x duplicate stack traces per error).
   - At inner layers, enrich the active span and re-raise:
     ```python
     except TimeoutError as exc:
         span = trace.get_current_span()
         span.record_exception(exc)
         span.set_status(Status(StatusCode.ERROR, "upstream_timeout"))
         raise
     ```
   - Log `logger.exception(...)` **once** in the top-level FastAPI/ASP.NET/worker exception middleware, and never write `except Exception: pass`.

5. **Context Propagation Across Async Tasks & Threads**:
   - Bind request/domain identifiers (`tenant_id`, `request_id`, `workflow_id`, `agent_name`) once per request using `structlog.contextvars.bind_contextvars(...)`, `.NET logger.BeginScope(...)`, or `AsyncLocalStorage` (`pino`), so every downstream call inherits them automatically without threading logger parameters everywhere.

6. **Automatic PII, Secret & Header Redaction (`OLOG-006`)**:
   - Install a central redacting processor/filter that masks values for keys matching `password`, `passwd`, `secret`, `token`, `api_key`, `apikey`, `authorization`, `cookie`, `set-cookie`, `private_key`, `client_secret`, and `connection_string`, plus regex patterns for `Bearer <jwt>` and `sk-...` keys.

7. **Payload Size Caps**:
   - Never log raw external HTTP responses, full SQL result sets, DataFrames, or multi-turn LLM histories directly. Log metadata (`status_code`, `row_count`, `bytes_len`, `sha256`) and truncate error body previews (`body[:1024]`).

8. **Hot-Loop & Probe Silence (`OLOG-007`)**:
   - Never emit `INFO` inside `for`/`while` batch loops or `/healthz`, `/readyz`, `/metrics` handlers. Accumulate counts (`processed`, `skipped`, `failed`, `duration_ms`) and emit **one** summary `INFO` event after the loop completes.

9. **Library vs App Entrypoint Separation (`OLOG-008`)**:
   - Libraries call `logging.getLogger(__name__)` only (never `logging.basicConfig(...)` at import time). Configure handlers/formatters exclusively inside the application entrypoint (`configure_logging()`).

10. **Replay-Safe Workflow & Actor Logging (`OLOG-009`)**:
    - Deterministic workflow engines (Dapr Workflows, Temporal, Durable Task) replay orchestrator code from the beginning at every step. Always wrap orchestrator logs (`if not ctx.is_replaying:`) or use `workflow.logger` so a 30-step workflow emits 30 logs instead of 465 duplicate logs.

## Verification
Run the AST & polyglot logging validator on any service directory:
```bash
python "${CLAUDE_SKILL_DIR}/../otel-review-and-validate/scripts/validate_otel_code.py" <src-dir>
```
