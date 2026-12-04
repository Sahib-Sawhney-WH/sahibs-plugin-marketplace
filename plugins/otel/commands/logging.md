---
description: "Refactor unstructured print(), f-string/$interpolated logs, missing exc_info tracebacks, and hot-loop spam into structured, trace-correlated JSON logs"
---

# `/otel:logging` - Structured Logging Refactor & Hardening

Upgrade application logging using `skills/otel-logging-best-practices/SKILL.md` and `skills/otel-logging-best-practices/references/polyglot-structured-logging.md`.

## Workflow
1. Run `python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" <path>` to locate `OLOG-001`..`OLOG-009` violations.
2. Replace `print()`/`Console.WriteLine()` with structured loggers (`structlog`, `[LoggerMessage]`, `pino`, `slog`, `SLF4J`).
3. Convert dynamic f-strings / `$"..."` templates into static message templates with structured key-value fields.
4. Fix `except` handlers (`exc_info=True` on handled errors; `span.record_exception(exc)` + `raise` at inner frames; single `logger.exception` at top boundary), add secret redaction, silence `/healthz` & tight loops, and guard replayable workflow logs (`if not ctx.is_replaying:`).
5. Re-run `validate_otel_code.py` until zero findings remain.
