#!/usr/bin/env python3
r"""
OpenTelemetry & Polyglot Structured Logging Code Validator (v1.1.0)
Zero-dependency static analyzer (Python AST + C#/.NET, TypeScript/Node.js, Go, Java).

Enforces:
  - OLOG-001: Unstructured `print(...)` / `Console.WriteLine(...)` in service modules
  - OLOG-002: Dynamic f-string / `+` / template literal inside Python/TS log message template
  - OLOG-003: Handled broad/unexpected exception logged via `logger.error(...)` without `exc_info=True`
  - OLOG-004: Duplicate `logger.exception(...)` + immediate `raise` log-and-rethrow amplification
  - OLOG-005: Silent `except Exception: pass` / bare `except: pass`
  - OLOG-006: Credential, API key, password, token, or Authorization header leaked in log call
  - OLOG-007: `INFO` log inside unthrottled `for`/`while` hot loop or `/healthz`/`/readyz` probe endpoint
  - OLOG-008: Module-level `logging.basicConfig(...)` outside `if __name__ == "__main__":`
  - OLOG-009: Unguarded `logger.*` inside replayable workflow orchestrator (`is_replaying` omitted)
  - OTEL-001: `SimpleSpanProcessor` paired with network `OTLPSpanExporter` / `OTLPTraceExporter`
  - OTEL-002: `TracerProvider()` / `MeterProvider()` / `LoggerProvider()` created inside per-request/task handler
  - OTEL-003: High-cardinality attribute (`user_id`, `request_id`, `trace_id`, `email`, `url.full`) on Metric `.add()`/`.record()`
  - OTEL-004: Retired/deprecated OpenTelemetry SemConv attributes (`http.method`, `http.status_code`, `net.peer.name`, `deployment.environment`, `gen_ai.system`)
  - OTEL-005: `TracerProvider` / `MeterProvider` / `LoggerProvider` configured with OTLP exporter but missing `shutdown()` / `force_flush()`
  - OTEL-SDK-002: TS/Node.js `new NodeSDK` / `new BasicTracerProvider` inside request handlers or `SimpleSpanProcessor` in production code
  - OTEL-LOG-001: C# `ILogger` string interpolation (`_logger.LogInformation($"Order {orderId}")`) instead of structured templates / `[LoggerMessage]`
  - OTEL-LOG-002: TS/Node.js string-interpolated log messages (`console.*` / `logger.*`) leaking PII, secrets, or auth headers
  - OTEL-SPAN-001: High-cardinality dynamic span/activity names (`tracer.startSpan(\`GET /users/${userId}\`)`, `ActivitySource.StartActivity($"User {userId}")`)
  - OTEL-SPAN-002: C# recording exceptions on `Activity` without `ActivityStatusCode.Error` or swallowing exceptions silently
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Set

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "bin", "obj", "dist", "build"}
CODE_EXTS = {".py", ".cs", ".ts", ".tsx", ".js", ".jsx", ".go", ".java"}

LOG_METHODS = {"debug", "info", "warning", "warn", "error", "critical", "fatal", "exception"}
LOGGER_NAMES = {"log", "logger", "_log", "_logger", "logging", "app_logger"}

SENSITIVE_TOKENS = (
    "password",
    "passwd",
    "secret",
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "id_token",
    "private_key",
    "client_secret",
    "connection_string",
    "authorization",
    "auth_header",
)
SAFE_METADATA_PREFIXES = ("has_", "is_", "use_", "allow_", "redact", "masked", "scrub")
SAFE_METADATA_SUFFIXES = (
    "_name",
    "_id",
    "_key_id",
    "_store",
    "_ref",
    "_path",
    "_type",
    "_count",
    "_length",
    "_len",
    "_present",
    "_exists",
    "_enabled",
    "_configured",
    "_redacted",
    "_masked",
    "_ttl",
)
HIGH_CARDINALITY_METRIC_KEYS = {
    "user_id",
    "user.id",
    "request_id",
    "request.id",
    "trace_id",
    "span_id",
    "session_id",
    "session.id",
    "order_id",
    "order.id",
    "email",
    "user.email",
    "url.full",
    "client.address",
}
RETIRED_SEMCONV: Dict[str, str] = {
    "net.peer.name": "server.address",
    "net.peer.port": "server.port",
    "net.host.name": "server.address",
    "http.method": "http.request.method",
    "http.status_code": "http.response.status_code",
    "http.url": "url.full (on spans only) or url.path",
    "http.target": "url.path and url.query",
    "http.scheme": "url.scheme",
    "http.request_content_length": "http.request.body.size",
    "db.system": "db.system.name",
    "db.statement": "db.query.text",
    "db.name": "db.namespace",
    "db.operation": "db.operation.name",
    "messaging.destination": "messaging.destination.name",
    "messaging.operation": "messaging.operation.type",
    "deployment.environment": "deployment.environment.name",
    "gen_ai.system": "gen_ai.provider.name",
    "gen_ai.usage.prompt_tokens": "gen_ai.usage.input_tokens",
    "gen_ai.usage.completion_tokens": "gen_ai.usage.output_tokens",
}
LIFECYCLE_NAME_TOKENS = (
    "otel",
    "telemetry",
    "tracing",
    "metrics",
    "logging",
    "lifespan",
    "startup",
    "bootstrap",
    "configure",
    "setup",
    "instrument",
)
LIFECYCLE_EXACT_NAMES = {"__init__", "main", "init_app", "create_app", "build_app"}
ROUTE_DECORATOR_TOKENS = (".get(", ".post(", ".put(", ".delete(", ".patch(", ".route(", ".tool(")
NARROW_EXPECTED_EXCEPTIONS = {
    "ValueError",
    "KeyError",
    "TypeError",
    "LookupError",
    "ValidationError",
    "HTTPException",
    "RequestValidationError",
    "PermissionError",
    "FileNotFoundError",
    "NotFoundError",
}
HEALTH_PATHS = {"/health", "/healthz", "/readyz", "/livez", "/metrics"}


@dataclass
class Finding:
    code: str
    severity: str  # CRITICAL | WARNING
    location: str
    message: str
    why: str
    fix: str


def _expr_name(expr: ast.expr) -> str:
    parts: List[str] = []
    cur = expr
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def _walk_current_scope(root: ast.AST) -> Iterator[ast.AST]:
    """Yield AST descendants without crossing into nested FunctionDef/AsyncFunctionDef/ClassDef bodies."""
    stack = list(ast.iter_child_nodes(root))
    while stack:
        node = stack.pop(0)
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            stack.extend(ast.iter_child_nodes(node))


def _is_logger_call(call: ast.Call) -> Optional[str]:
    if not isinstance(call.func, ast.Attribute):
        return None
    method = call.func.attr
    if method not in LOG_METHODS:
        return None
    owner = _expr_name(call.func.value)
    owner_tail = owner.split(".")[-1].lower()
    if owner_tail in LOGGER_NAMES or owner_tail.endswith(("logger", "_log")):
        return method
    return None


def _is_sensitive_identifier(identifier: str) -> bool:
    low = identifier.lower()
    if low.startswith(SAFE_METADATA_PREFIXES) or low.endswith(SAFE_METADATA_SUFFIXES):
        return False
    return any(tok in low for tok in SENSITIVE_TOKENS)


def _contains_sensitive_name(expr: ast.expr) -> Optional[str]:
    if isinstance(expr, ast.Call):
        fn_name = _expr_name(expr.func).split(".")[-1].lower()
        if fn_name in {"len", "bool", "redact", "mask", "scrub"}:
            return None
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        if "REDACTED" in expr.value.upper():
            return None
        low_const = expr.value.lower()
        if "bearer sk-" in low_const or "sk-ant-" in low_const:
            return "api_key"
        return None
    for sub in ast.walk(expr):
        if isinstance(sub, ast.Name):
            if _is_sensitive_identifier(sub.id):
                return sub.id
        elif isinstance(sub, ast.Attribute):
            if _is_sensitive_identifier(sub.attr):
                return sub.attr
        elif isinstance(sub, ast.Subscript) and isinstance(sub.slice, ast.Constant) and isinstance(sub.slice.value, str):
            if _is_sensitive_identifier(sub.slice.value):
                return sub.slice.value
    return None


def _is_main_guard(stmt: ast.AST) -> bool:
    if not isinstance(stmt, ast.If):
        return False
    src = ast.unparse(stmt.test) if hasattr(ast, "unparse") else ""
    return "__name__" in src and "__main__" in src


EXTENDED_SAFE_SUFFIXES = SAFE_METADATA_SUFFIXES + (
    "_tokens",
    "_verified",
    "_domain",
    "_hash",
    "_digest",
    "cancel_token",
    "cancellation_token",
    "csrf_token",
    "page_token",
    "next_token",
    "continuation_token",
    "sync_token",
)
JS_CS_SECRET_TOKENS = SENSITIVE_TOKENS + ("token", "cookie", "set_cookie", "bearer")
JS_CS_PII_TOKENS = ("ssn", "social_security", "credit_card", "card_number", "email", "phone_number")


def _strip_c_comments(text: str) -> str:
    """Replace // and /* ... */ comments with spaces while preserving line numbers and string literals."""
    out: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "@" and nxt == '"':
            out.append('@"')
            i += 2
            while i < n:
                if text[i] == '"' and i + 1 < n and text[i + 1] == '"':
                    out.append('""')
                    i += 2
                elif text[i] == '"':
                    out.append('"')
                    i += 1
                    break
                else:
                    out.append(text[i])
                    i += 1
        elif ch in ('"', "'", "`"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = text[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                i += 1
                if c == quote:
                    break
        elif ch == "/" and nxt == "/":
            out.append("  ")
            i += 2
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
        elif ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n:
                if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _extract_balanced(text: str, open_idx: int, open_ch: str, close_ch: str, max_len: int = 6000) -> Optional[str]:
    """Return substring inside balanced (open_ch..close_ch) starting at text[open_idx] == open_ch."""
    if open_idx >= len(text) or text[open_idx] != open_ch:
        return None
    depth = 1
    i = open_idx + 1
    limit = min(len(text), open_idx + max_len)
    while i < limit and depth > 0:
        c = text[i]
        if c == "@" and i + 1 < limit and text[i + 1] == '"':
            i += 2
            while i < limit:
                if text[i] == '"' and i + 1 < limit and text[i + 1] == '"':
                    i += 2
                elif text[i] == '"':
                    i += 1
                    break
                else:
                    i += 1
            continue
        if c in ('"', "'"):
            q = c
            i += 1
            while i < limit:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == q:
                    i += 1
                    break
                i += 1
            continue
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i]
        i += 1
    return None


def _line_of_offset(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _find_sensitive_in_js_cs_expr(expr_text: str, include_pii: bool = False) -> Optional[str]:
    if "REDACTED" in expr_text.upper():
        return None
    if re.search(r"\.(?:length|Length)\b", expr_text):
        return None
    if re.match(r"^\s*(?:Boolean|redact|mask|scrub|len)\s*\(", expr_text):
        return None
    low_expr = expr_text.lower()
    if "bearer sk-" in low_expr or "sk-ant-" in low_expr:
        return "api_key"
    token_pool = JS_CS_SECRET_TOKENS + (JS_CS_PII_TOKENS if include_pii else ())
    for raw_tok in re.findall(r"[A-Za-z_][A-Za-z0-9_-]*", expr_text):
        if raw_tok.lower() in {"req", "request", "res", "headers", "header", "body", "user", "ctx", "env", "process", "config"}:
            continue
        norm = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", raw_tok.replace("-", "_")).lower()
        if norm.startswith(SAFE_METADATA_PREFIXES) or norm.endswith(EXTENDED_SAFE_SUFFIXES):
            continue
        if any(st == norm or f"_{st}" in f"_{norm}_" or st in norm for st in token_pool):
            return raw_tok
    return None


class OTelCodeValidator:
    def __init__(self) -> None:
        self.findings: List[Finding] = []

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(Finding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in CODE_EXTS and item.name != "validate_otel_code.py":
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Target path does not exist", "File missing.", "Pass a valid path.")

        for f in files:
            if f.name == "validate_otel_code.py":
                continue
            self._validate_file(f)
        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _validate_file(self, filepath: Path) -> None:
        try:
            text = filepath.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return

        ext = filepath.suffix.lower()
        if ext == ".py":
            self._check_python(filepath, text)
        elif ext == ".cs":
            self._check_csharp(filepath, text)
        elif ext in {".ts", ".tsx", ".js", ".jsx"}:
            self._check_ts_js(filepath, text)
        elif ext in {".go", ".java"}:
            self._check_go_java(filepath, text, ext)

        self._check_shared_otel_patterns(filepath, text)

    def _check_python(self, filepath: Path, text: str) -> None:
        try:
            tree = ast.parse(text, filename=str(filepath))
        except SyntaxError as exc:
            self.add("PARSE-001", "CRITICAL", f"{filepath}:{exc.lineno or 1}", f"Python syntax error: {exc.msg}", "Cannot parse AST.", "Fix syntax.")
            return

        is_test_or_cli = (
            filepath.name.startswith("test_")
            or filepath.name.endswith("_test.py")
            or any(p in {"tests", "scripts", "cli"} for p in filepath.parts)
            or "argparse" in text
            or "typer" in text
        )

        main_guard_call_ids: Set[int] = set()
        for stmt in tree.body:
            if _is_main_guard(stmt):
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.Call):
                        main_guard_call_ids.add(id(sub))
            elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                if _expr_name(stmt.value.func) in {"logging.basicConfig", "basicConfig"}:
                    self.add(
                        "OLOG-008",
                        "WARNING",
                        f"{filepath}:{stmt.lineno}",
                        "Module-level `logging.basicConfig(...)` executed on import",
                        "Importing this module mutates global root logger handlers across the entire process.",
                        "Move `configure_logging()` into the application entrypoint startup (`lifespan` / `main()`).",
                    )

        metric_vars: Set[str] = set()
        has_provider_with_otlp = False
        has_otel_shutdown = False

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                cname = _expr_name(node.value.func)
                if cname.endswith(("create_counter", "create_up_down_counter", "create_histogram")):
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name):
                            metric_vars.add(tgt.id)
                if cname.endswith(("TracerProvider", "MeterProvider", "LoggerProvider")) and "OTLP" in text:
                    has_provider_with_otlp = True

            if isinstance(node, ast.Call):
                cname = _expr_name(node.func)
                if cname.endswith(("TracerProvider", "MeterProvider", "LoggerProvider")) and "OTLP" in text:
                    has_provider_with_otlp = True
                if isinstance(node.func, ast.Attribute) and node.func.attr in {"shutdown", "force_flush"}:
                    owner_low = _expr_name(node.func.value).lower()
                    if not any(pool_tok in owner_low for pool_tok in ("executor", "pool")):
                        has_otel_shutdown = True
                if cname.endswith("SimpleSpanProcessor"):
                    arg_src = ast.unparse(node) if hasattr(ast, "unparse") else ""
                    if "OTLP" in arg_src or "Otlp" in arg_src:
                        self.add(
                            "OTEL-001",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            "`SimpleSpanProcessor` paired with network `OTLPSpanExporter`",
                            "Blocks the calling thread/event-loop on every single `span.end()` with synchronous network export.",
                            "Replace `SimpleSpanProcessor` with `BatchSpanProcessor`.",
                        )

                if not is_test_or_cli and cname == "print" and id(node) not in main_guard_call_ids:
                    self.add(
                        "OLOG-001",
                        "WARNING",
                        f"{filepath}:{node.lineno}",
                        "Unstructured `print(...)` called in service module",
                        "Bypasses JSON formatting, severity levels, `trace_id`/`span_id` injection, and corrupts `stdio` protocols.",
                        "Use a structured logger (`structlog.get_logger(__name__)` or `logging.getLogger(__name__)`).",
                    )

                log_method = _is_logger_call(node)
                if log_method:
                    self._check_python_log_call(filepath, node, log_method)

                if isinstance(node.func, ast.Attribute) and node.func.attr in {"add", "record"}:
                    owner = _expr_name(node.func.value).split(".")[-1]
                    if owner in metric_vars or owner.lower().endswith(("counter", "histogram")):
                        attrs_arg = node.args[1] if len(node.args) >= 2 else None
                        for kw in node.keywords:
                            if kw.arg == "attributes":
                                attrs_arg = kw.value
                        if isinstance(attrs_arg, ast.Dict):
                            for k in attrs_arg.keys:
                                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                                    if k.value.lower() in HIGH_CARDINALITY_METRIC_KEYS:
                                        self.add(
                                            "OTEL-003",
                                            "CRITICAL",
                                            f"{filepath}:{node.lineno}",
                                            f"High-cardinality attribute `{k.value}` recorded on metric `{owner}.{node.func.attr}(...)`",
                                            "Unbounded label values cause time-series cardinality explosions and Prometheus/Mimir OOM crashes.",
                                            f"Remove `{k.value}` from metric attributes; attach it to spans/logs and correlate via Exemplars.",
                                        )

            if isinstance(node, ast.ExceptHandler):
                self._check_python_except(filepath, node)

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._check_python_function(filepath, node)

        if has_provider_with_otlp and not has_otel_shutdown and not is_test_or_cli:
            self.add(
                "OTEL-005",
                "WARNING",
                f"{filepath}:1",
                "OpenTelemetry provider initialized with OTLP exporter without `.shutdown()` or `.force_flush()`",
                "Buffered spans and metrics in memory are lost when containers terminate on `SIGTERM`.",
                "Call `provider.shutdown()` inside FastAPI `lifespan` teardown or `atexit`.",
            )

    def _check_python_log_call(self, filepath: Path, call: ast.Call, method: str) -> None:
        if call.args:
            msg = call.args[0]
            if isinstance(msg, ast.JoinedStr) and any(isinstance(v, ast.FormattedValue) for v in msg.values):
                self.add(
                    "OLOG-002",
                    "WARNING",
                    f"{filepath}:{call.lineno}",
                    f"Dynamic f-string interpolated into `logger.{method}(f\"...\")` message template",
                    "Every distinct variable value creates a unique message string, breaking log-template grouping and indexing.",
                    "Pass a static event/template string and structured fields (`log.info(\"order.paid\", order_id=oid)` or `extra={...}`).",
                )
            elif isinstance(msg, ast.BinOp) and isinstance(msg.op, (ast.Add, ast.Mod)):
                self.add(
                    "OLOG-002",
                    "WARNING",
                    f"{filepath}:{call.lineno}",
                    f"Eager string concatenation/formatting inside `logger.{method}(...)`",
                    "Breaks structured log template fingerprinting and pays formatting cost even when level is disabled.",
                    "Use static message templates with structured key-value fields.",
                )
            elif isinstance(msg, ast.Call) and isinstance(msg.func, ast.Attribute) and msg.func.attr == "format":
                self.add(
                    "OLOG-002",
                    "WARNING",
                    f"{filepath}:{call.lineno}",
                    f"`.format(...)` interpolated into `logger.{method}(...)` message template",
                    "Destroys static message template grouping in log backends.",
                    "Use static message templates and pass variables as structured fields.",
                )

        for arg in call.args:
            leaked = _contains_sensitive_name(arg)
            if leaked:
                self.add(
                    "OLOG-006",
                    "CRITICAL",
                    f"{filepath}:{call.lineno}",
                    f"Sensitive variable/field `{leaked}` passed into `logger.{method}(...)`",
                    "Leaks credentials, API keys, or session tokens into centralized log storage.",
                    f"Remove `{leaked}` from log arguments and configure a redacting log processor.",
                )
                break
        for kw in call.keywords:
            if kw.arg and _is_sensitive_identifier(kw.arg):
                if not (isinstance(kw.value, ast.Constant) and kw.value.value == "[REDACTED]"):
                    self.add(
                        "OLOG-006",
                        "CRITICAL",
                        f"{filepath}:{call.lineno}",
                        f"Sensitive keyword `{kw.arg}=...` logged in `logger.{method}(...)`",
                        "Leaks secrets or tokens into log storage.",
                        f"Omit `{kw.arg}` or redact it via a central log processor.",
                    )
                    break
            leaked_kw = _contains_sensitive_name(kw.value)
            if leaked_kw:
                self.add(
                    "OLOG-006",
                    "CRITICAL",
                    f"{filepath}:{call.lineno}",
                    f"Sensitive value `{leaked_kw}` passed to `logger.{method}(...)`",
                    "Leaks credentials or tokens into log storage.",
                    f"Remove `{leaked_kw}` from log output.",
                )
                break

    def _check_python_except(self, filepath: Path, handler: ast.ExceptHandler) -> None:
        exc_type_name = _expr_name(handler.type).split(".")[-1] if handler.type else ""
        is_broad = (handler.type is None) or exc_type_name in {"Exception", "BaseException"}
        is_narrow_expected = bool(exc_type_name and exc_type_name in NARROW_EXPECTED_EXCEPTIONS)

        if is_broad and len(handler.body) == 1:
            only = handler.body[0]
            if isinstance(only, ast.Pass) or (
                isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant) and only.value.value is Ellipsis
            ):
                self.add(
                    "OLOG-005",
                    "CRITICAL",
                    f"{filepath}:{handler.lineno}",
                    "Silent broad exception handler (`except: pass` / `except Exception: pass`)",
                    "Swallows runtime failures with zero trace, metric, or log visibility.",
                    "Catch a narrow expected exception, re-raise, or log with `exc_info=True`.",
                )
                return

        has_raise = any(isinstance(n, ast.Raise) for n in _walk_current_scope(handler))
        direct_final_raise = bool(handler.body and isinstance(handler.body[-1], ast.Raise))
        top_level_calls = {
            id(stmt.value)
            for stmt in handler.body
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)
        }

        for sub in _walk_current_scope(handler):
            if not isinstance(sub, ast.Call):
                continue
            lmethod = _is_logger_call(sub)
            if not lmethod:
                continue
            kw_map = {kw.arg: kw.value for kw in sub.keywords if kw.arg}
            has_exc_info = (
                lmethod == "exception"
                or (
                    "exc_info" in kw_map
                    and not (isinstance(kw_map["exc_info"], ast.Constant) and kw_map["exc_info"].value is False)
                )
            )
            if has_exc_info and direct_final_raise and id(sub) in top_level_calls:
                self.add(
                    "OLOG-004",
                    "WARNING",
                    f"{filepath}:{sub.lineno}",
                    f"`logger.{lmethod}(...)` followed by `raise` (log-and-rethrow duplication)",
                    "Logging full stack traces and re-raising at intermediate frames emits duplicate error events at every caller.",
                    "Record on the active span (`span.record_exception(exc)`) and `raise`; log `logger.exception(...)` once at the top boundary.",
                )
            elif lmethod in {"error", "critical", "fatal"} and not has_exc_info and not has_raise and not is_narrow_expected:
                self.add(
                    "OLOG-003",
                    "CRITICAL",
                    f"{filepath}:{sub.lineno}",
                    f"Handled exception logged via `logger.{lmethod}(...)` without `exc_info=True`",
                    "Permanently discards the exception traceback, making root-cause analysis in production impossible.",
                    "Use `logger.exception(...)` or pass `exc_info=True`.",
                )

    def _check_python_function(self, filepath: Path, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        fn_low = fn.name.lower()
        dec_srcs = [ast.unparse(dec) if hasattr(ast, "unparse") else "" for dec in fn.decorator_list]
        has_route_dec = any(any(tok in d.lower() for tok in ROUTE_DECORATOR_TOKENS) for d in dec_srcs)
        has_lifecycle_dec = any(
            "asynccontextmanager" in d or "on_event" in d or "lifespan" in d.lower() for d in dec_srcs
        )
        is_init = (
            not has_route_dec
            and (
                has_lifecycle_dec
                or fn_low in LIFECYCLE_EXACT_NAMES
                or fn_low.startswith("test_")
                or any(tok in fn_low for tok in LIFECYCLE_NAME_TOKENS)
            )
        )

        if not is_init:
            for sub in _walk_current_scope(fn):
                if isinstance(sub, ast.Call) and _expr_name(sub.func).endswith(
                    ("TracerProvider", "MeterProvider", "LoggerProvider")
                ):
                    self.add(
                        "OTEL-002",
                        "CRITICAL",
                        f"{filepath}:{sub.lineno}",
                        f"`{_expr_name(sub.func)}(...)` instantiated inside `{fn.name}()`",
                        "Creating OpenTelemetry providers per request/task leaks exporter background threads and gRPC channels.",
                        "Initialize `TracerProvider`/`MeterProvider`/`LoggerProvider` once at startup and call `trace.get_tracer(__name__)`.",
                    )

        is_health_route = False
        is_workflow_orch = False
        for dec_src in dec_srcs:
            if any(f'"{hp}"' in dec_src or f"'{hp}'" in dec_src for hp in HEALTH_PATHS):
                is_health_route = True
            if "workflow" in dec_src.lower() and "activity" not in dec_src.lower():
                is_workflow_orch = True
        if fn.args.args and fn.args.args[0].annotation is not None:
            ann_tail = _expr_name(fn.args.args[0].annotation).split(".")[-1]
            if ann_tail in {"DaprWorkflowContext", "OrchestrationContext"}:
                is_workflow_orch = True

        if is_health_route:
            for sub in _walk_current_scope(fn):
                if isinstance(sub, ast.Call) and _is_logger_call(sub) == "info":
                    self.add(
                        "OLOG-007",
                        "WARNING",
                        f"{filepath}:{sub.lineno}",
                        f"`logger.info(...)` inside health/probe handler `{fn.name}()`",
                        "Kubernetes kubelet probes hit `/healthz` every few seconds across all pods, flooding log pipelines.",
                        "Remove probe `INFO` logs or downgrade to `DEBUG`.",
                    )

        for sub in _walk_current_scope(fn):
            if isinstance(sub, (ast.For, ast.AsyncFor, ast.While)):
                has_modulo_sample = any(
                    isinstance(t, ast.BinOp) and isinstance(t.op, ast.Mod)
                    for n in _walk_current_scope(sub)
                    if isinstance(n, ast.If)
                    for t in ast.walk(n.test)
                )
                if has_modulo_sample:
                    continue
                for inner in _walk_current_scope(sub):
                    if isinstance(inner, ast.Call) and _is_logger_call(inner) == "info":
                        self.add(
                            "OLOG-007",
                            "WARNING",
                            f"{filepath}:{inner.lineno}",
                            f"Unthrottled `logger.info(...)` inside `{type(sub).__name__}` loop in `{fn.name}()`",
                            "Per-item `INFO` logging inside loops causes massive log-volume spikes on large batches.",
                            "Accumulate counters inside the loop and emit a single post-loop summary `INFO` event (or use `DEBUG`).",
                        )
                        break

        if is_workflow_orch:
            fn_src = ast.unparse(fn) if hasattr(ast, "unparse") else ""
            if "is_replaying" not in fn_src and "workflow.logger" not in fn_src:
                for sub in _walk_current_scope(fn):
                    if isinstance(sub, ast.Call) and _is_logger_call(sub):
                        self.add(
                            "OLOG-009",
                            "WARNING",
                            f"{filepath}:{sub.lineno}",
                            f"Unguarded logger call inside replayable workflow `{fn.name}()`",
                            "Deterministic workflow engines replay orchestrator history at every step, re-emitting duplicate logs.",
                            "Guard logs with `if not ctx.is_replaying:` or use a replay-aware workflow logger.",
                        )
                        break

    def _check_csharp(self, filepath: Path, text: str) -> None:
        clean = _strip_c_comments(text)
        is_service = any(tok in clean for tok in ("ILogger", "WebApplication", "ControllerBase", "BackgroundService"))

        for idx, line in enumerate(clean.splitlines(), start=1):
            if is_service and "Console.WriteLine(" in line:
                self.add(
                    "OLOG-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`Console.WriteLine(...)` used in .NET service code",
                    "Bypasses `ILogger<T>` JSON formatting, scopes, and OpenTelemetry `TraceId`/`SpanId` correlation.",
                    "Inject `ILogger<T>` or use `[LoggerMessage]` source-generated methods.",
                )

        # C# ILogger string interpolation / concatenation (OTEL-LOG-001) & secret leak (OLOG-006)
        for m in re.finditer(r"\b(Log(?:Information|Warning|Error|Critical|Debug|Trace)|Log)\s*\(", clean):
            method_name = m.group(1)
            open_paren = m.end() - 1
            call_args = _extract_balanced(clean, open_paren, "(", ")", max_len=2000)
            if call_args is None:
                continue
            if method_name == "Log" and "LogLevel." not in call_args:
                continue
            lineno = _line_of_offset(clean, m.start())

            has_interp = False
            for im in re.finditer(r"(?:\$@|@\$|\$)\"((?:[^\"\\]|\\.|\"\")*)\"", call_args):
                if re.search(r"(?<!\{)\{[^{}]+\}", im.group(1)):
                    has_interp = True
                    break
            has_concat = bool(
                re.search(r"\"[^\"]*\"\s*\+\s*[A-Za-z_]", call_args)
                or re.search(r"\bstring\.Format\s*\(", call_args)
            )
            if has_interp or has_concat:
                self.add(
                    "OTEL-LOG-001",
                    "WARNING",
                    f"{filepath}:{lineno}",
                    f"C# string interpolation/concatenation inside `{method_name}(...)` instead of structured message template (`CA2254`)",
                    "Destroys structured `{PropertyName}` capture, allocates strings when disabled, and breaks log-template grouping in OTel / App Insights.",
                    "Use structured message templates (`_logger.LogInformation(\"Order {OrderId}\", orderId)`) or compile-time `[LoggerMessage]`.",
                )

            if "REDACTED" not in call_args.upper():
                non_template = re.sub(r"(?<!\$)\"(?:[^\"\\]|\\.)*\"", '""', call_args)
                leaked = _find_sensitive_in_js_cs_expr(non_template, include_pii=False)
                if leaked:
                    self.add(
                        "OLOG-006",
                        "CRITICAL",
                        f"{filepath}:{lineno}",
                        f"Potential credential/secret `{leaked}` logged in C# `{method_name}(...)` call",
                        "Leaks sensitive material into telemetry storage.",
                        f"Remove `{leaked}` from log arguments and rely on redaction middleware.",
                    )

        # C# High-cardinality ActivitySource.StartActivity($"User {userId}") (OTEL-SPAN-001)
        for m in re.finditer(r"\bStartActivity\s*\(", clean):
            open_paren = m.end() - 1
            call_args = _extract_balanced(clean, open_paren, "(", ")", max_len=1500)
            if call_args is None:
                continue
            lineno = _line_of_offset(clean, m.start())
            first_arg = call_args.split(",", 1)[0].strip()
            first_arg_unlabeled = re.sub(r"^name\s*:\s*", "", first_arg).strip()
            im = re.match(r"^(?:\$@|@\$|\$)\"((?:[^\"\\]|\\.|\"\")*)\"$", first_arg_unlabeled)
            is_high_card = False
            if im and re.search(r"(?<!\{)\{[^{}]+\}", im.group(1)):
                body = im.group(1).strip()
                if not re.match(
                    r"^(?:chat|embeddings|execute_tool|invoke_agent)\s+\{[A-Za-z0-9_.]*(?:model|agent|tool)[A-Za-z0-9_.]*\}$",
                    body,
                    re.I,
                ):
                    is_high_card = True
            elif re.search(r"\"[^\"]*\"\s*\+\s*[A-Za-z0-9_.]", first_arg_unlabeled) or "string.Format(" in first_arg_unlabeled:
                is_high_card = True

            if is_high_card:
                self.add(
                    "OTEL-SPAN-001",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "High-cardinality dynamic activity name passed to `StartActivity(...)`",
                    "Interpolating IDs or request parameters into `Activity` names fragments trace grouping and explodes `spanmetrics` series.",
                    "Pass a static low-cardinality operation name (`activitySource.StartActivity(\"Users.Get\")`) and attach IDs via `activity?.SetTag(\"user.id\", userId)`.",
                )

        # C# Activity exception status & silent catch swallowing (OTEL-SPAN-002)
        covered_exc_offsets: Set[int] = set()
        for m in re.finditer(r"\bcatch\b\s*(?:\(\s*([^)]*)\))?\s*(?:when\s*\([^)]*\)\s*)?\{", clean):
            catch_param = (m.group(1) or "").strip()
            open_brace = m.end() - 1
            catch_body = _extract_balanced(clean, open_brace, "{", "}", max_len=6000)
            if catch_body is None:
                continue
            catch_line = _line_of_offset(clean, m.start())
            body_start_offset = open_brace + 1

            exc_calls = list(
                re.finditer(
                    r"\.(?:RecordException|AddException)\s*\(|new\s+ActivityEvent\s*\(\s*\"exception\"",
                    catch_body,
                )
            )
            has_err_status = bool(
                re.search(r"ActivityStatusCode\.Error|\"otel\.status_code\"\s*,\s*\"ERROR\"", catch_body)
            )
            if exc_calls:
                for ec in exc_calls:
                    covered_exc_offsets.add(body_start_offset + ec.start())
                if not has_err_status:
                    err_line = _line_of_offset(clean, body_start_offset + exc_calls[0].start())
                    self.add(
                        "OTEL-SPAN-002",
                        "WARNING",
                        f"{filepath}:{err_line}",
                        "Exception recorded on `Activity` without setting `ActivityStatusCode.Error`",
                        "In .NET OpenTelemetry, `AddException`/`RecordException` records an exception event but leaves `Activity.Status` as `Unset`, reporting failed traces as healthy.",
                        "Call `activity?.SetStatus(ActivityStatusCode.Error, ex.Message)` alongside `activity?.AddException(ex)`.",
                    )
                continue

            stripped_body = catch_body.strip()
            is_broad = (not catch_param) or bool(
                re.match(r"^(?:global::)?(?:System\.)?Exception(?:\s+[A-Za-z_][A-Za-z0-9_]*)?$", catch_param)
            )
            has_visibility = bool(
                re.search(
                    r"\bthrow\b|\bLog(?:Information|Warning|Error|Critical|Debug|Trace)\b|\.(?:Log|SetStatus)\s*\(|\b(?:_?logger|Console)\b",
                    catch_body,
                )
            )
            if stripped_body == "" or (is_broad and not has_visibility):
                self.add(
                    "OTEL-SPAN-002",
                    "CRITICAL",
                    f"{filepath}:{catch_line}",
                    "Exception swallowed silently in C# `catch` block without setting `ActivityStatusCode.Error`, logging, or rethrowing",
                    "Hides production failures with zero trace error status, log record, or caller notification.",
                    "Record error status (`activity?.AddException(ex); activity?.SetStatus(ActivityStatusCode.Error, ex.Message);`), log with `ILogger`, or `throw;`.",
                )

        for em in re.finditer(r"\.(?:RecordException|AddException)\s*\(", clean):
            if em.start() in covered_exc_offsets:
                continue
            if not re.search(r"ActivityStatusCode\.Error|\"otel\.status_code\"\s*,\s*\"ERROR\"", clean):
                err_line = _line_of_offset(clean, em.start())
                self.add(
                    "OTEL-SPAN-002",
                    "WARNING",
                    f"{filepath}:{err_line}",
                    "Exception recorded on `Activity` without setting `ActivityStatusCode.Error`",
                    "Leaves `Activity.Status` as `Unset` on failed spans.",
                    "Call `activity?.SetStatus(ActivityStatusCode.Error, ex.Message)` alongside `AddException`/`RecordException`.",
                )

    def _check_ts_js(self, filepath: Path, text: str) -> None:
        clean = _strip_c_comments(text)
        low_name = filepath.name.lower()
        is_test_file = low_name.endswith(
            (".test.ts", ".spec.ts", ".test.tsx", ".spec.tsx", ".test.js", ".spec.js", ".test.jsx", ".spec.jsx")
        ) or any(p in {"__tests__", "tests", "test"} for p in filepath.parts)

        for idx, line in enumerate(clean.splitlines(), start=1):
            if re.search(r"\b(?:logger|log|_logger)\.(?:info|warn|warning|error|debug|fatal)\s*\(\s*`[^`]*\$\{", line):
                self.add(
                    "OLOG-002",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "Template literal `` `...${...}` `` passed as `logger.*` / `log.*` message",
                    "Prevents `pino`/structured loggers from indexing fields and grouping static message templates.",
                    "Pass structured object first and static message second (`logger.info({ orderId }, \"order.processed\")`).",
                )
            if "SimpleSpanProcessor" in line and "OTLP" in line:
                self.add(
                    "OTEL-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "`SimpleSpanProcessor` paired with `OTLPTraceExporter`",
                    "Performs blocking export on every span completion.",
                    "Use `BatchSpanProcessor`.",
                )
            if not is_test_file and re.search(r"\bnew\s+SimpleSpanProcessor\s*\(", line) and "InMemorySpanExporter" not in clean:
                self.add(
                    "OTEL-SDK-002",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`SimpleSpanProcessor` used in production TypeScript/Node.js code",
                    "Exports spans synchronously on every `span.end()`, blocking the Node.js event loop under production load.",
                    "Replace `SimpleSpanProcessor` with `BatchSpanProcessor` (reserve `SimpleSpanProcessor` for unit tests with `InMemorySpanExporter`).",
                )

        # TS/Node.js SDK / Provider instantiated inside request handlers (OTEL-SDK-002)
        reported_sdk_lines: Set[int] = set()
        handler_scopes: List[tuple[int, str]] = []
        for hm in re.finditer(
            r"\b(?:(?:app|router|server|fastify|hono)\s*\.\s*(?:get|post|put|delete|patch|all|use|route)|createServer)\s*\(",
            clean,
        ):
            open_p = hm.end() - 1
            body = _extract_balanced(clean, open_p, "(", ")", max_len=8000)
            if body is not None:
                handler_scopes.append((open_p + 1, body))

        for fm in re.finditer(
            r"(?:@(?:Get|Post|Put|Delete|Patch|All)\s*\([^)]*\)\s*(?:public\s+|private\s+)?(?:async\s+)?[A-Za-z0-9_]+\s*\([^)]*\)\s*(?::[^{]+)?\{|"
            r"(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+(?:GET|POST|PUT|DELETE|PATCH|handler|handleRequest)\s*\([^)]*\)\s*(?::[^{]+)?\{|"
            r"\(\s*(?:req|request|ctx)\s*(?::[^,)]+)?,\s*(?:res|reply|response|next)\b[^)]*\)\s*(?::[^{=]+)?=>\s*\{)",
            clean,
        ):
            open_b = fm.end() - 1
            body = _extract_balanced(clean, open_b, "{", "}", max_len=8000)
            if body is not None:
                handler_scopes.append((open_b + 1, body))

        for scope_offset, scope_body in handler_scopes:
            for pm in re.finditer(
                r"\bnew\s+(NodeSDK|BasicTracerProvider|NodeTracerProvider|MeterProvider|LoggerProvider)\s*\(",
                scope_body,
            ):
                sdk_line = _line_of_offset(clean, scope_offset + pm.start())
                if sdk_line not in reported_sdk_lines:
                    reported_sdk_lines.add(sdk_line)
                    cls_name = pm.group(1)
                    self.add(
                        "OTEL-SDK-002",
                        "WARNING",
                        f"{filepath}:{sdk_line}",
                        f"`new {cls_name}(...)` instantiated inside request handler instead of once at startup",
                        "Creating OpenTelemetry SDK/Provider instances per request leaks background batch timers, sockets, and memory.",
                        f"Initialize `{cls_name}` once in an instrumentation entrypoint (`--import ./instrumentation.mjs`) before starting the HTTP server.",
                    )

        # TS/Node.js string-interpolated log messages with PII/secrets (OTEL-LOG-002)
        for lm in re.finditer(
            r"\b(?:console\.(?:log|info|warn|error|debug)|(?:logger|log|_logger)\.(?:info|warn|warning|error|debug|fatal|trace))\s*\(",
            clean,
        ):
            open_p = lm.end() - 1
            call_args = _extract_balanced(clean, open_p, "(", ")", max_len=2500)
            if call_args is None or "REDACTED" in call_args.upper():
                continue
            lineno = _line_of_offset(clean, lm.start())
            leaked_tok: Optional[str] = None

            for tm in re.finditer(r"`((?:[^`\\]|\\.)*)`", call_args):
                tpl_body = tm.group(1)
                if "bearer sk-" in tpl_body.lower() or "sk-ant-" in tpl_body.lower():
                    leaked_tok = "api_key"
                    break
                for expr_m in re.finditer(r"\$\{([^}]+)\}", tpl_body):
                    cand = _find_sensitive_in_js_cs_expr(expr_m.group(1), include_pii=True)
                    if cand:
                        leaked_tok = cand
                        break
                if leaked_tok:
                    break

            if not leaked_tok and "+" in call_args and re.search(r"[\"'][^\"']*[\"']\s*\+|\+\s*[\"'][^\"']*[\"']", call_args):
                non_str = re.sub(r"[\"'](?:[^\"'\\]|\\.)*[\"']", '""', call_args)
                leaked_tok = _find_sensitive_in_js_cs_expr(non_str, include_pii=True)

            if leaked_tok:
                self.add(
                    "OTEL-LOG-002",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    f"String-interpolated TypeScript/Node.js log leaks sensitive/PII value `{leaked_tok}`",
                    "Interpolating auth headers, tokens, secrets, or PII into `console.*` / `logger.*` ships raw sensitive data to log storage and bypasses key-based redaction.",
                    f"Remove `{leaked_tok}` from interpolated log strings and configure `pino` `redact.paths` + Collector OTTL scrubbing.",
                )

        # TS/Node.js high-cardinality span names (OTEL-SPAN-001)
        for sm in re.finditer(r"\b(?:startSpan|startActiveSpan)\s*\(", clean):
            open_p = sm.end() - 1
            call_args = _extract_balanced(clean, open_p, "(", ")", max_len=2000)
            if call_args is None:
                continue
            lineno = _line_of_offset(clean, sm.start())
            stripped_args = call_args.lstrip()
            is_high_card_span = False
            tm = re.match(r"^`((?:[^`\\]|\\.)*)`", stripped_args)
            if tm and "${" in tm.group(1):
                tpl_body = tm.group(1).strip()
                if not re.match(
                    r"^(?:chat|embeddings|execute_tool|invoke_agent)\s+\$\{[A-Za-z0-9_.]*(?:model|agent|tool)[A-Za-z0-9_.]*\}$",
                    tpl_body,
                    re.I,
                ):
                    is_high_card_span = True
            elif re.match(r"^(?:\"[^\"]*\"|'[^']*')\s*\+\s*[A-Za-z0-9_.$]", stripped_args):
                is_high_card_span = True

            if is_high_card_span:
                self.add(
                    "OTEL-SPAN-001",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "High-cardinality dynamic span name passed to `startSpan` / `startActiveSpan`",
                    "Embedding user IDs, order IDs, or raw URLs in span names breaks trace grouping and causes `spanmetrics` cardinality explosions.",
                    "Use a static low-cardinality span name (`tracer.startActiveSpan(\"GET /users/{id}\", ...)`) and pass dynamic IDs via `span.setAttribute(\"user.id\", userId)`.",
                )

    def _check_go_java(self, filepath: Path, text: str, ext: str) -> None:
        for idx, raw in enumerate(text.splitlines(), start=1):
            line = re.sub(r"(?<!:)//.*", "", raw)
            if ext == ".go" and "slog." in text and "fmt.Printf(" in line:
                self.add("OLOG-001", "WARNING", f"{filepath}:{idx}", "`fmt.Printf` mixed into `slog`-instrumented Go package", "Bypasses structured JSON output and trace attributes.", "Use `slog.InfoContext(ctx, ...)` / `slog.ErrorContext(ctx, ...)`.")
            if ext == ".java" and "System.out.println(" in line:
                self.add("OLOG-001", "WARNING", f"{filepath}:{idx}", "`System.out.println` used in Java service", "Bypasses SLF4J/Logback structured JSON and MDC `trace_id`.", "Use SLF4J `LoggerFactory.getLogger(...)` with structured key-value arguments.")

    def _check_shared_otel_patterns(self, filepath: Path, text: str) -> None:
        low_text = text.lower()
        if not any(
            tok in low_text
            for tok in (
                "opentelemetry",
                "set_attribute(",
                "setattribute(",
                "settag(",
                "gen_ai.",
                "activitysource",
                "startspan(",
                "startactivespan(",
                "nodesdk",
                "tracerprovider",
            )
        ):
            return
        for idx, raw in enumerate(text.splitlines(), start=1):
            line = re.sub(r"(?<!:)//.*", "", raw.split("#", 1)[0])
            for old_attr, new_attr in RETIRED_SEMCONV.items():
                if f'"{old_attr}"' in line or f"'{old_attr}'" in line:
                    self.add(
                        "OTEL-004",
                        "WARNING",
                        f"{filepath}:{idx}",
                        f"Retired/deprecated OpenTelemetry attribute `{old_attr}` used",
                        f"`{old_attr}` was superseded in OpenTelemetry Semantic Conventions v1.29+ / SemConv-GenAI.",
                        f"Replace `{old_attr}` with `{new_attr}`.",
                    )


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        good_py = root / "orders_service.py"
        good_py.write_text(
            """
import structlog
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

log = structlog.get_logger(__name__)
meter = metrics.get_meter(__name__)
req_counter = meter.create_counter("http.server.requests")

def app_lifespan():
    tp = TracerProvider(resource=Resource.create({"service.name": "orders", "deployment.environment.name": "prod"}))
    tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    return tp

def shutdown_otel(tp: TracerProvider):
    tp.shutdown()

def process_order(order_id: str, secret_name: str, api_key_id: str) -> bool:
    req_counter.add(1, {"http.request.method": "POST", "http.route": "/orders/{id}", "gen_ai.provider.name": "openai"})
    try:
        log.info("order.processing", order_id=order_id, secret_name=secret_name, api_key_id=api_key_id)
        return True
    except ValueError:
        log.error("order.invalid_input", order_id=order_id)
        return False
""",
            encoding="utf-8",
        )
        good_ts = root / "clean_server.ts"
        good_ts.write_text(
            """
import { NodeSDK } from "@opentelemetry/sdk-node";
import { BatchSpanProcessor } from "@opentelemetry/sdk-trace-base";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-grpc";
import { trace } from "@opentelemetry/api";
import pino from "pino";

const sdk = new NodeSDK({ spanProcessors: [new BatchSpanProcessor(new OTLPTraceExporter())] });
sdk.start();
const logger = pino();
const tracer = trace.getTracer("orders");

export async function handleOrder(orderId: string, inputTokens: number, hasToken: boolean) {
  return tracer.startActiveSpan("POST /orders/{id}", async (span) => {
    span.setAttribute("order.id", orderId);
    logger.info({ orderId, inputTokens, hasToken }, "order.accepted");
    span.end();
  });
}
""",
            encoding="utf-8",
        )
        good_cs = root / "CleanOrdersService.cs"
        good_cs.write_text(
            """
using System.Diagnostics;
using Microsoft.Extensions.Logging;

public class CleanOrdersService {
    private static readonly ActivitySource Source = new("Orders.Api");
    private readonly ILogger<CleanOrdersService> _logger;

    public void Execute(string orderId, string apiKeyId) {
        using var activity = Source.StartActivity("Orders.Execute", ActivityKind.Internal);
        activity?.SetTag("order.id", orderId);
        try {
            _logger.LogInformation("Processing order {OrderId} with key {ApiKeyId}", orderId, apiKeyId);
        } catch (Exception ex) {
            activity?.AddException(ex);
            activity?.SetStatus(ActivityStatusCode.Error, ex.Message);
            _logger.LogError(ex, "Order {OrderId} failed", orderId);
            throw;
        }
    }
}
""",
            encoding="utf-8",
        )
        v_good = OTelCodeValidator()
        assert v_good.validate_paths([good_py, good_ts, good_cs]), f"Expected good files to pass: {v_good.findings}"
        assert v_good.findings == [], f"Expected 0 findings on good files, got {v_good.findings}"

        bad_py = root / "bad_service.py"
        bad_py.write_text(
            """
import logging
from opentelemetry import metrics
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
meter = metrics.get_meter(__name__)
order_counter = meter.create_counter("orders.processed")

def create_order(user_id: str, api_key: str, items: list):
    tp = TracerProvider(attributes={"deployment.environment": "prod", "gen_ai.system": "openai"})
    tp.add_span_processor(SimpleSpanProcessor(OTLPSpanExporter()))
    print("starting checkout")
    order_counter.add(1, {"user_id": user_id})
    logger.info(f"Checking out {user_id} with {api_key}")
    for item in items:
        logger.info("item processed %s", item)
    try:
        risky = items[0]
    except Exception as exc:
        logger.error("Checkout failed")
        return None
    try:
        other = items[1]
    except Exception as exc:
        logger.exception("boom")
        raise RuntimeError("wrap") from exc
    try:
        third = items[2]
    except Exception:
        pass
    return risky

def wf_orchestrator(ctx: DaprWorkflowContext, x: str):
    logger.info("step started")
    return x

if __name__ == "__main__":
    print("cli banner ok")
""",
            encoding="utf-8",
        )
        bad_cs = root / "BadController.cs"
        bad_cs.write_text(
            """
using System.Diagnostics;
public class BadController {
    private static readonly ActivitySource ActivitySource = new("Users");
    private readonly ILogger<BadController> _logger;
    public void Run(string userId, string orderId, string password) {
        using var activity = ActivitySource.StartActivity($"User {userId}");
        Console.WriteLine(orderId);
        _logger.LogInformation($"Order {orderId} with {password}");
        try {
            DoWork();
        } catch (Exception ex) {
            activity?.RecordException(ex);
        }
    }
}
""",
            encoding="utf-8",
        )
        bad_ts = root / "bad_handler.ts"
        bad_ts.write_text(
            """
import { NodeSDK } from "@opentelemetry/sdk-node";
import { trace } from "@opentelemetry/api";

const tracer = trace.getTracer("users");
app.get("/users/:id", (req, res) => {
  const sdk = new NodeSDK({});
  sdk.start();
  console.log(`Auth header: ${req.headers.authorization}`);
  const span = tracer.startSpan(`GET /users/${req.params.id}`);
  span.end();
});
""",
            encoding="utf-8",
        )
        v_bad = OTelCodeValidator()
        assert not v_bad.validate_paths([bad_py, bad_cs, bad_ts])
        codes = {f.code for f in v_bad.findings}
        for expected in (
            "OLOG-001",
            "OLOG-002",
            "OLOG-003",
            "OLOG-004",
            "OLOG-005",
            "OLOG-006",
            "OLOG-007",
            "OLOG-008",
            "OLOG-009",
            "OTEL-001",
            "OTEL-002",
            "OTEL-003",
            "OTEL-004",
            "OTEL-005",
            "OTEL-SDK-002",
            "OTEL-LOG-001",
            "OTEL-LOG-002",
            "OTEL-SPAN-001",
            "OTEL-SPAN-002",
        ):
            assert expected in codes, f"Missing expected code {expected} in {codes}"

    print("PASS  validate_otel_code.py self-test (OLOG-001..009, OTEL-001..005, OTEL-SDK-002, OTEL-LOG-001..002 & OTEL-SPAN-001..002 verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate OpenTelemetry & structured logging code.")
    parser.add_argument("paths", nargs="*", help="Files or directories to scan")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.print_help()
        return 1

    validator = OTelCodeValidator()
    passed = validator.validate_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in validator.findings]}, indent=2))
    else:
        print(f"# OpenTelemetry & Logging Code Audit ({'PASSED' if passed else 'BLOCKED'})\n")
        for f in validator.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}`: {f.message}\n  Why: {f.why}\n  Fix: {f.fix}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
