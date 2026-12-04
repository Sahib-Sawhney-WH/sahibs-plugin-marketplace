---
description: "Refactor unstructured print(), f-string/$interpolated logs, missing exc_info tracebacks, and hot-loop spam into structured, trace-correlated JSON logs"
---

# `/otel:logging` - Structured Logging Refactor & Hardening

Refactor unstructured or noisy logging into trace-correlated structured JSON using `${CLAUDE_PLUGIN_ROOT}/skills/otel-logging-best-practices/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/otel-logging-best-practices/references/polyglot-structured-logging.md`.

## Procedural Checklist
- [ ] **1. Run Baseline Audit**: Locate `OLOG-001..009` and `OTEL-LOG-001..002` findings across the target codebase:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/otel-review-and-validate/scripts/validate_otel_code.py" <target>
  ```
- [ ] **2. Replace Stdout & Interpolated Templates (`OLOG-001`, `OLOG-002`, `OTEL-LOG-001`)**:
  - Replace `print()` / `Console.WriteLine()` with structured loggers (`structlog`, `[LoggerMessage]`, `pino`, `slog`, `SLF4J`).
  - Convert Python `f"..."`, TS `` `...${...}` ``, and C# `$"..."` `ILogger` calls into static message templates + structured key-value fields.
- [ ] **3. Fix Exception & Boundary Discipline (`OLOG-003..005`, `OTEL-SPAN-002`)**:
  - Add `exc_info=True` / `Exception` parameter on handled errors; replace intermediate log-and-rethrow with `span.record_exception(exc)` + `StatusCode.ERROR` + `raise`; eliminate silent `except: pass` / empty `catch`.
- [ ] **4. Scrub Secrets, Throttle Loops & Guard Replays (`OLOG-006..009`, `OTEL-LOG-002`)**:
  - Remove tokens/passwords/headers/PII from logs, move `INFO` logs out of `/healthz` and `for`/`while` loops, move `basicConfig()` to startup, and guard replayable workflows (`if not ctx.is_replaying:`).
- [ ] **5. Re-Verify Zero Findings**: Re-run `validate_otel_code.py` until clean.
