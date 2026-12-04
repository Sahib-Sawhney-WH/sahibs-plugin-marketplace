#!/usr/bin/env python3
"""
OpenTelemetry & Polyglot Structured Logging Code Validator (v1.0.1)
Zero-dependency static analyzer (Python AST + C#, TypeScript/JS, Go, Java).

Enforces:
  - OLOG-001: Unstructured `print(...)` / `Console.WriteLine(...)` in service modules
  - OLOG-002: Dynamic f-string / `+` / `$"..."` / template literal inside log message template
  - OLOG-003: Handled broad/unexpected exception logged via `logger.error(...)` without `exc_info=True`
  - OLOG-004: Duplicate `logger.exception(...)` + immediate `raise` log-and-rethrow amplification
  - OLOG-005: Silent `except Exception: pass` / bare `except: pass`
  - OLOG-006: Credential, API key, password, token, or Authorization header leaked in log call
  - OLOG-007: `INFO` log inside unthrottled `for`/`while` hot loop or `/healthz`/`/readyz` probe endpoint
  - OLOG-008: Module-level `logging.basicConfig(...)` outside `if __name__ == "__main__":`
  - OLOG-009: Unguarded `logger.*` inside replayable workflow orchestrator (`is_replaying` omitted)
  - OTEL-001: `SimpleSpanProcessor` paired with network `OTLPSpanExporter`
  - OTEL-002: `TracerProvider()` / `MeterProvider()` / `LoggerProvider()` created inside per-request/task handler
  - OTEL-003: High-cardinality attribute (`user_id`, `request_id`, `trace_id`, `email`, `url.full`) on Metric `.add()`/`.record()`
  - OTEL-004: Retired/deprecated OpenTelemetry SemConv attributes (`http.method`, `http.status_code`, `net.peer.name`, `deployment.environment`, `gen_ai.system`)
  - OTEL-005: `TracerProvider` / `MeterProvider` / `LoggerProvider` configured with OTLP exporter but missing `shutdown()` / `force_flush()`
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
        is_service = any(tok in text for tok in ("ILogger", "WebApplication", "ControllerBase", "BackgroundService"))
        for idx, raw in enumerate(text.splitlines(), start=1):
            line = re.sub(r"(?<!:)//.*", "", raw)
            if is_service and "Console.WriteLine(" in line:
                self.add(
                    "OLOG-001",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "`Console.WriteLine(...)` used in .NET service code",
                    "Bypasses `ILogger<T>` JSON formatting, scopes, and OpenTelemetry `TraceId`/`SpanId` correlation.",
                    "Inject `ILogger<T>` or use `[LoggerMessage]` source-generated methods.",
                )
            if re.search(r"\bLog(?:Information|Warning|Error|Critical|Debug|Trace)\s*\(\s*(?:[A-Za-z0-9_]+\s*,\s*)?\$\"", line):
                self.add(
                    "OLOG-002",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "C# string interpolation `$\"...\"` passed to `ILogger.Log*` (`CA2254`)",
                    "Destroys structured property capture (`{OrderId}`) and message-template grouping in Application Insights / OTel.",
                    "Use structured templates (`_logger.LogInformation(\"Order {OrderId}\", orderId)`) or `[LoggerMessage]`.",
                )
            if re.search(r"\bLog(?:Information|Warning|Error|Debug)\b[^;]*\b(?:password|apiKey|clientSecret|connectionString)\b", line, re.I):
                if "REDACTED" not in line.upper():
                    self.add(
                        "OLOG-006",
                        "CRITICAL",
                        f"{filepath}:{idx}",
                        "Potential credential/secret logged in C# `ILogger` call",
                        "Leaks sensitive material into telemetry storage.",
                        "Remove secret arguments from log calls.",
                    )

    def _check_ts_js(self, filepath: Path, text: str) -> None:
        for idx, raw in enumerate(text.splitlines(), start=1):
            line = re.sub(r"(?<!:)//.*", "", raw)
            if re.search(r"\b(?:logger|log)\.(?:info|warn|error|debug|fatal)\s*\(\s*`[^`]*\$\{", line):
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
            for tok in ("opentelemetry", "set_attribute(", "setattribute(", "settag(", "gen_ai.", "activitysource")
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
        v_good = OTelCodeValidator()
        assert v_good.validate_paths([good_py]), f"Expected good_py to pass: {v_good.findings}"
        assert v_good.findings == [], f"Expected 0 findings on good_py, got {v_good.findings}"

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
public class BadController {
    private readonly ILogger<BadController> _logger;
    public void Run(string orderId, string password) {
        Console.WriteLine(orderId);
        _logger.LogInformation($"Order {orderId} with {password}");
    }
}
""",
            encoding="utf-8",
        )
        v_bad = OTelCodeValidator()
        assert not v_bad.validate_paths([bad_py, bad_cs])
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
        ):
            assert expected in codes, f"Missing expected code {expected} in {codes}"

    print("PASS  validate_otel_code.py self-test (OLOG-001..009 & OTEL-001..005 verified with zero false positives)")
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
