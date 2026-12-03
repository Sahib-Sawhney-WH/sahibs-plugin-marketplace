#!/usr/bin/env python3
"""
Open-Source Dapr & Dapr Agents Code Validator (v3.1)
Zero-dependency static analyzer (Python AST + polyglot .NET/TS/Go/Java + dependency manifests).

Detects:
  - DPKG-001/002: Retired `dapr-ext-*` packages & proprietary `diagrid` / `Diagrid.AI` dependencies
  - DPY-001:      Python sync `from dapr.clients import DaprClient` used inside `async with DaprClient()`
  - DAG-001:      Removed pre-1.0 `dapr-agents` APIs (`AssistantAgent`, `AgentService`, `DurableAgent.from_context`, `MCPToolProvider`, `VectorMemory`)
  - DAG-ORCH-006: `DurableAgent` subagent passed in `tools=[sub]` without `sub.register(runtime)`
  - DAG-SEC-001:  Hardcoded LLM API keys (`sk-...`, `sk-ant-...`)
  - DWF-DET-001:  Non-deterministic clock/UUID/random/env calls inside workflow orchestrators (Python, .NET, TS, Go, Java)
  - DWF-DET-002:  Blocking/async sleep (`time.sleep`, `asyncio.sleep`, `Task.Delay`, `Thread.Sleep`) inside workflows
  - DWF-DET-003:  Direct network/file/DaprClient I/O inside workflow orchestrators
  - DWF-DET-004:  Invalid `ctx.when_all` / `ctx.when_any` method call in Python workflows
  - DK8S-006:     Prefixed Dapr Jobs callback route (`/api/job/...`, `/dapr/job/...`) instead of root `/job/{name}`
  - DPS-SUB-001:  Pub/Sub subscriber `except Exception:` returning `{"status": "SUCCESS"}` (silent message loss)
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Set

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "bin", "obj", "dist", "build"}
CODE_EXTENSIONS = {".py", ".cs", ".ts", ".js", ".go", ".java", ".toml", ".txt", ".csproj"}

HARDCODED_KEY_RE = re.compile(
    r"""(?:api_key|OPENAI_API_KEY|ANTHROPIC_API_KEY)\s*=\s*["'](sk-[A-Za-z0-9_-]{8,})["']"""
)
PRE_V1_AGENT_SYMBOLS = {
    "AssistantAgent": "Use `DurableAgent` + `AgentRunner` in `dapr-agents` v1.x.",
    "AgentService": "Use `AgentRunner().serve(agent, port=...)` in `dapr-agents` v1.x.",
    "MCPToolProvider": "Use declarative `kind: MCPServer` or `MCPClient` (`dapr_agents.tool.mcp`).",
    "VectorMemory": "Use `ConversationDaprStateMemory` (`dapr_agents.memory`) or a Dapr tool.",
}
PREFIXXED_JOB_ROUTE_RE = re.compile(
    r"""(?:\.\s*(?:post|MapPost|Post)\s*\(\s*["'])(/[A-Za-z0-9_-]+/job/[^"']*)["']"""
)


@dataclass
class CodeFinding:
    code: str
    severity: str  # CRITICAL | WARNING | SUGGESTION
    location: str
    message: str
    why: str
    fix: str


class DaprCodeValidator:
    def __init__(self) -> None:
        self.findings: List[CodeFinding] = []

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(CodeFinding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in CODE_EXTENSIONS or item.name == "package.json":
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Target file/folder missing.", "Pass an existing path.")

        for f in files:
            self._validate_file(f)

        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _validate_file(self, filepath: Path) -> None:
        try:
            text = filepath.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return

        name_low = filepath.name.lower()
        suffix = filepath.suffix.lower()

        if name_low == "pyproject.toml" or (name_low.startswith("requirements") and suffix == ".txt"):
            self._check_python_deps(filepath, text)
            return
        if suffix == ".csproj":
            self._check_dotnet_deps(filepath, text)
            return
        if name_low == "package.json":
            return

        if suffix == ".py":
            self._check_python_ast(filepath, text)
        elif suffix == ".cs":
            self._check_csharp(filepath, text)
        elif suffix in {".ts", ".js"}:
            self._check_typescript(filepath, text)
        elif suffix in {".go", ".java"}:
            self._check_go_or_java(filepath, text, suffix)

    # -------------------------------------------------------------------------
    # Dependency Manifest Checks
    # -------------------------------------------------------------------------

    def _check_python_deps(self, filepath: Path, text: str) -> None:
        # Detect pinned `dapr` minor version (e.g., dapr==1.17.3 -> 17, dapr>=1.19.0 -> 19)
        pinned_minor: Optional[int] = None
        for raw_line in text.splitlines():
            clean = raw_line.split("#", 1)[0]
            m = re.search(r"""(?:^|["'\s])dapr(?:\[[A-Za-z0-9_,-]+\])?\s*(?:==|~=|>=|<=|>|<)\s*1\.(\d+)""", clean)
            if m:
                pinned_minor = int(m.group(1))
                break

        for idx, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.split("#", 1)[0].strip()
            for retired, extra in (
                ("dapr-ext-workflow", "dapr[workflow]>=1.19.0"),
                ("dapr-ext-fastapi", "dapr[fastapi]>=1.19.0"),
                ("dapr-ext-grpc", "dapr[grpc]>=1.19.0"),
            ):
                if re.search(rf"\b{re.escape(retired)}\b", line):
                    # Valid and expected when repo intentionally pins Dapr 1.12..1.18 (e.g., AKS 1.17.x-msft)
                    if pinned_minor is not None and pinned_minor < 19:
                        continue
                    is_pre_1_0_ext = bool(re.search(rf"{re.escape(retired)}\s*(?:==|>=|~=)\s*0\.", line))
                    severity = "CRITICAL" if (pinned_minor is not None and pinned_minor >= 19) or is_pre_1_0_ext else "WARNING"
                    self.add(
                        "DPKG-001",
                        severity,
                        f"{filepath}:{idx}",
                        f"Standalone `{retired}` declared (folded into `{extra}` in Dapr 1.19+)",
                        f"`{retired}` was merged into `{extra}` starting in Dapr 1.19.0 (keep `{retired}` only when pinning `dapr<1.19`).",
                        f"For Dapr 1.19+, replace `{retired}` with `\"{extra}\"`; if intentionally targeting Dapr 1.17/1.18, pin `dapr==1.17.x` explicitly.",
                    )
            if re.search(r"""(?:^|["'\s])diagrid(?:\[|[><=~!\s"']|$)""", line):
                self.add(
                    "DPKG-002",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Proprietary `diagrid` Python package detected",
                    "Locks code to BUSL-1.1 commercial Catalyst wrappers instead of open-source CNCF Dapr.",
                    "Use `\"dapr[workflow,fastapi]>=1.19.0\"` and `dapr-agents>=1.0.9`.",
                )

    def _check_dotnet_deps(self, filepath: Path, text: str) -> None:
        for idx, line in enumerate(text.splitlines(), start=1):
            if "Diagrid.AI" in line:
                self.add(
                    "DPKG-002",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Proprietary `Diagrid.AI.*` NuGet package detected",
                    "Locks .NET agent code to proprietary Catalyst SDKs.",
                    "Use open-source `Dapr.AI` (`>= 1.19.1`) + `Dapr.Workflow`.",
                )

    # -------------------------------------------------------------------------
    # Python AST Checks
    # -------------------------------------------------------------------------

    def _check_python_ast(self, filepath: Path, text: str) -> None:
        for idx, line in enumerate(text.splitlines(), start=1):
            if HARDCODED_KEY_RE.search(line):
                self.add(
                    "DAG-SEC-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Hardcoded LLM API key literal in source code",
                    "Committed API keys leak credentials immediately.",
                    "Use Dapr `conversation.*` component (`DaprChatClient`) or environment/secret-store injection.",
                )

        try:
            tree = ast.parse(text, filename=str(filepath))
        except SyntaxError as exc:
            self.add(
                "PARSE-001",
                "CRITICAL",
                f"{filepath}:{exc.lineno or 1}",
                f"Python syntax error: {exc.msg}",
                "File cannot be imported or executed.",
                "Fix Python syntax.",
            )
            return

        sync_dapr_client_aliases: Set[str] = set()
        durable_agent_vars: Set[str] = set()
        registered_agent_vars: Set[str] = set()
        subagent_tool_usages: List[tuple[str, int]] = []
        module_functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {
            n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                for alias in node.names:
                    bound = alias.asname or alias.name
                    if mod == "dapr.clients" and alias.name == "DaprClient":
                        sync_dapr_client_aliases.add(bound)
                    if mod.startswith("dapr_agents") and alias.name in PRE_V1_AGENT_SYMBOLS:
                        self.add(
                            "DAG-001",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            f"Removed pre-1.0 symbol `{alias.name}` imported from `{mod}`",
                            f"`{alias.name}` does not exist in `dapr-agents` v1.x and raises `ImportError`.",
                            PRE_V1_AGENT_SYMBOLS[alias.name],
                        )

            # Track `x = DurableAgent(...)` assignments
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                cname = _call_name(node.value)
                if cname in {"DurableAgent", "agents.DurableAgent"}:
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name):
                            durable_agent_vars.add(tgt.id)
                    for kw in node.value.keywords:
                        if kw.arg == "tools" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            for elt in kw.value.elts:
                                if isinstance(elt, ast.Name):
                                    subagent_tool_usages.append((elt.id, node.lineno))

            if isinstance(node, ast.Call):
                cname = _call_name(node)
                if cname == "DurableAgent.from_context":
                    self.add(
                        "DAG-001",
                        "CRITICAL",
                        f"{filepath}:{node.lineno}",
                        "`DurableAgent.from_context(...)` does not exist in `dapr-agents` v1.x",
                        "Pre-1.0 hallucinated helper; raises `AttributeError` at runtime.",
                        "Instantiate `DurableAgent(...)` at module/startup scope and run via `AgentRunner`.",
                    )
                if cname in PRE_V1_AGENT_SYMBOLS:
                    self.add(
                        "DAG-001",
                        "CRITICAL",
                        f"{filepath}:{node.lineno}",
                        f"Removed pre-1.0 `{cname}(...)` constructor called",
                        f"`{cname}` was removed in `dapr-agents` v1.x.",
                        PRE_V1_AGENT_SYMBOLS[cname],
                    )
                # Track `sub.register(runtime)`
                if isinstance(node.func, ast.Attribute) and node.func.attr == "register" and isinstance(node.func.value, ast.Name):
                    registered_agent_vars.add(node.func.value.id)

            # Check `async with DaprClient()` using synchronous `dapr.clients.DaprClient`
            if isinstance(node, ast.AsyncWith):
                for item in node.items:
                    if isinstance(item.context_expr, ast.Call):
                        cname = _call_name(item.context_expr)
                        if cname in sync_dapr_client_aliases:
                            self.add(
                                "DPY-001",
                                "CRITICAL",
                                f"{filepath}:{node.lineno}",
                                f"Synchronous `{cname}` from `dapr.clients` used inside `async with`",
                                "Raises `TypeError: 'DaprClient' object does not support the asynchronous context manager protocol` at runtime.",
                                "Import `from dapr.clients.aio import DaprClient` for async code.",
                            )

            # Check functions (Workflow orchestrators, Jobs routes, Pub/Sub handlers)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._check_python_function(filepath, node, module_functions)

        for var_name, lineno in subagent_tool_usages:
            if var_name in durable_agent_vars and var_name not in registered_agent_vars:
                self.add(
                    "DAG-ORCH-006",
                    "WARNING",
                    f"{filepath}:{lineno}",
                    f"`DurableAgent` `{var_name}` passed in `tools=[...]` without `{var_name}.register(runtime)`",
                    "Subagents execute as child workflows; omitting `.register(runtime)` causes child-workflow lookup failures.",
                    f"Share a `WorkflowRuntime` and call `{var_name}.register(runtime)` before starting.",
                )

    def _check_python_function(
        self,
        filepath: Path,
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        module_functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef],
    ) -> None:
        is_workflow = False
        is_subscriber = False

        for dec in fn.decorator_list:
            dname = _decorator_name(dec)
            if dname == "workflow" or dname.endswith(".workflow"):
                is_workflow = True
            if dname.endswith(".subscribe"):
                is_subscriber = True
            if isinstance(dec, ast.Call) and dname.endswith(".post") and dec.args:
                arg0 = dec.args[0]
                if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                    route = arg0.value
                    if re.match(r"^/[A-Za-z0-9_-]+/job/", route):
                        self.add(
                            "DK8S-006",
                            "CRITICAL",
                            f"{filepath}:{dec.lineno}",
                            f"Dapr Jobs callback mounted at prefixed path `{route}`",
                            "`daprd` always delivers scheduled jobs to `POST /job/<name>` at the root of `app-port`; prefixed paths return 404.",
                            "Mount the handler at `@app.post(\"/job/{job_name}\")`.",
                        )

        if is_workflow:
            self._check_python_workflow_body(filepath, fn, module_functions, visited=set())
        if is_subscriber:
            self._check_python_subscriber_body(filepath, fn)

    def _check_python_workflow_body(
        self,
        filepath: Path,
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        module_functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef],
        visited: Set[str],
    ) -> None:
        if fn.name in visited:
            return
        visited.add(fn.name)
        ctx_param = fn.args.args[0].arg if fn.args.args else "ctx"

        for sub in ast.walk(fn):
            # Trace `yield from helper_gen(...)` into same-module helper generators
            if isinstance(sub, ast.YieldFrom) and isinstance(sub.value, ast.Call):
                hname = _call_name(sub.value)
                if hname in module_functions:
                    self._check_python_workflow_body(filepath, module_functions[hname], module_functions, visited)

            # Detect unordered `set` iteration that schedules workflow tasks (`DWF-DET-005`)
            if isinstance(sub, ast.For):
                iter_is_set = isinstance(sub.iter, (ast.Set, ast.SetComp)) or (
                    isinstance(sub.iter, ast.Call) and _call_name(sub.iter) == "set"
                )
                if iter_is_set and any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in ast.walk(sub)):
                    self.add(
                        "DWF-DET-005",
                        "WARNING",
                        f"{filepath}:{sub.lineno}",
                        f"Workflow `{fn.name}` schedules yielded tasks while iterating over an unordered `set`",
                        "Python salts set hash order per process (`PYTHONHASHSEED`), causing replay non-determinism across restarts or replicas.",
                        "Wrap the set in `sorted(...)` before iterating to schedule workflow steps.",
                    )

            if not isinstance(sub, ast.Call):
                continue
            cname = _call_name(sub)
            loc = f"{filepath}:{sub.lineno}"

            if cname in {
                "datetime.now",
                "datetime.utcnow",
                "datetime.datetime.now",
                "datetime.datetime.utcnow",
                "time.time",
                "uuid.uuid4",
                "uuid4",
                "os.getenv",
            } or cname.startswith("random."):
                self.add(
                    "DWF-DET-001",
                    "CRITICAL",
                    loc,
                    f"Non-deterministic `{cname}()` inside workflow `{fn.name}`",
                    "Workflow orchestrators replay from history; wall-clock, random, UUID, or env reads diverge on replay (`NonDeterministicWorkflowError`).",
                    f"Use `{ctx_param}.current_utc_datetime` for time, or move `{cname}()` into a `@wf_runtime.activity`.",
                )
            elif cname in {"time.sleep", "asyncio.sleep", "sleep"}:
                self.add(
                    "DWF-DET-002",
                    "CRITICAL",
                    loc,
                    f"`{cname}()` called inside workflow `{fn.name}`",
                    "Blocking/async sleep stalls the workflow worker thread and breaks replay timers.",
                    f"Use `yield {ctx_param}.create_timer(timedelta(...))`.",
                )
            elif (
                cname in {"DaprClient", "open"}
                or cname.startswith(("requests.", "httpx.", "aiohttp.", "urllib.request."))
            ):
                self.add(
                    "DWF-DET-003",
                    "CRITICAL",
                    loc,
                    f"Direct I/O `{cname}(...)` inside workflow `{fn.name}`",
                    "Direct network/sidecar/file I/O inside an orchestrator re-executes on every replay checkpoint.",
                    f"Move `{cname}(...)` into an `@activity` and invoke via `yield {ctx_param}.call_activity(...)`.",
                )
            elif cname in {f"{ctx_param}.when_all", f"{ctx_param}.when_any"}:
                helper = cname.split(".")[-1]
                self.add(
                    "DWF-DET-004",
                    "CRITICAL",
                    loc,
                    f"`{cname}(...)` does not exist on `DaprWorkflowContext`",
                    f"In Python `dapr.ext.workflow`, `{helper}` is a module-level function, not a context method.",
                    f"Import `{helper}` from `dapr.ext.workflow` and `yield {helper}(tasks)`.",
                )

    def _check_python_subscriber_body(self, filepath: Path, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for sub in ast.walk(fn):
            if isinstance(sub, ast.ExceptHandler):
                for stmt in ast.walk(sub):
                    if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Dict):
                        for k, v in zip(stmt.value.keys, stmt.value.values):
                            if (
                                isinstance(k, ast.Constant)
                                and k.value == "status"
                                and isinstance(v, ast.Constant)
                                and str(v.value).upper() == "SUCCESS"
                            ):
                                self.add(
                                    "DPS-SUB-001",
                                    "WARNING",
                                    f"{filepath}:{stmt.lineno}",
                                    f"Subscriber `{fn.name}` returns `status: SUCCESS` inside an `except` block",
                                    "Acknowledging exceptions as `SUCCESS` silently drops messages without retrying or routing to `deadLetterTopic`.",
                                    "Return `{\"status\": \"RETRY\"}` for transient errors or `{\"status\": \"DROP\"}` for poison payloads.",
                                )

    # -------------------------------------------------------------------------
    # Polyglot (.NET, TypeScript, Go, Java) Checks
    # -------------------------------------------------------------------------

    def _check_csharp(self, filepath: Path, text: str) -> None:
        for m in PREFIXXED_JOB_ROUTE_RE.finditer(text):
            lineno = text[: m.start()].count("\n") + 1
            self.add(
                "DK8S-006",
                "CRITICAL",
                f"{filepath}:{lineno}",
                f"Dapr Jobs endpoint mapped at prefixed path `{m.group(1)}`",
                "`daprd` delivers scheduled jobs to `POST /job/<name>` at the root path.",
                "Use `app.MapPost(\"/job/{jobName}\", ...)` (or `app.MapDaprScheduledJob(...)`).",
            )

        if re.search(r":\s*Workflow\s*<", text):
            for idx, line in enumerate(text.splitlines(), start=1):
                stripped = line.split("//", 1)[0]
                for bad, code, fix in (
                    (r"\bDateTime\.(?:Now|UtcNow)\b", "DWF-DET-001", "Use `context.CurrentUtcDateTime`."),
                    (r"\bGuid\.NewGuid\s*\(", "DWF-DET-001", "Generate GUIDs inside a `WorkflowActivity`."),
                    (r"\b(?:Task\.Delay|Thread\.Sleep)\s*\(", "DWF-DET-002", "Use `await context.CreateTimer(...)`."),
                    (r"\bnew\s+HttpClient\s*\(", "DWF-DET-003", "Move HTTP calls into a `WorkflowActivity`."),
                ):
                    if re.search(bad, stripped):
                        self.add(
                            code,
                            "CRITICAL",
                            f"{filepath}:{idx}",
                            f"Non-deterministic call (`{bad}`) in .NET `Workflow` class",
                            "Violates Dapr Workflow replay determinism.",
                            fix,
                        )

    def _check_typescript(self, filepath: Path, text: str) -> None:
        for m in PREFIXXED_JOB_ROUTE_RE.finditer(text):
            lineno = text[: m.start()].count("\n") + 1
            self.add(
                "DK8S-006",
                "CRITICAL",
                f"{filepath}:{lineno}",
                f"Dapr Jobs callback mounted at prefixed path `{m.group(1)}`",
                "`daprd` invokes `POST /job/<name>` at root.",
                "Mount at `app.post(\"/job/:name\", ...)`.",
            )

        if "WorkflowContext" in text or "TWorkflow" in text or "registerWorkflow" in text:
            # Scan generator function* blocks used as Dapr TS workflows
            for m in re.finditer(r"function\s*\*[^{]*\{([\s\S]*?)\n\}", text):
                base_line = text[: m.start()].count("\n") + 1
                body = m.group(1)
                for offset, line in enumerate(body.splitlines(), start=1):
                    stripped = line.split("//", 1)[0]
                    for bad, code, fix in (
                        (r"\bDate\.now\s*\(", "DWF-DET-001", "Use `ctx.getCurrentUtcDateTime()`."),
                        (r"\bMath\.random\s*\(", "DWF-DET-001", "Move randomness into an activity."),
                        (r"\brandomUUID\s*\(", "DWF-DET-001", "Generate UUIDs inside an activity."),
                        (r"\bfetch\s*\(", "DWF-DET-003", "Move `fetch()` into an activity (`yield ctx.callActivity(...)`)."),
                    ):
                        if re.search(bad, stripped):
                            self.add(code, "CRITICAL", f"{filepath}:{base_line + offset}", f"Non-deterministic call in TS workflow generator", "Breaks workflow replay determinism.", fix)

    def _check_go_or_java(self, filepath: Path, text: str, suffix: str) -> None:
        is_wf = (suffix == ".go" and "workflow.WorkflowContext" in text) or (
            suffix == ".java" and "implements Workflow" in text
        )
        if not is_wf:
            return
        patterns = (
            [
                (r"\btime\.Now\s*\(", "DWF-DET-001", "Use `ctx.CurrentUTCDateTime()`."),
                (r"\btime\.Sleep\s*\(", "DWF-DET-002", "Use `ctx.CreateTimer(...)`."),
                (r"\buuid\.New\s*\(", "DWF-DET-001", "Generate UUIDs inside an activity."),
            ]
            if suffix == ".go"
            else [
                (r"\b(?:Instant|LocalDateTime)\.now\s*\(", "DWF-DET-001", "Use `ctx.getCurrentInstant()`."),
                (r"\bUUID\.randomUUID\s*\(", "DWF-DET-001", "Generate UUIDs inside a `WorkflowActivity`."),
                (r"\bThread\.sleep\s*\(", "DWF-DET-002", "Use `ctx.createTimer(...)`."),
            ]
        )
        for idx, line in enumerate(text.splitlines(), start=1):
            stripped = line.split("//", 1)[0]
            for bad, code, fix in patterns:
                if re.search(bad, stripped):
                    self.add(code, "CRITICAL", f"{filepath}:{idx}", "Non-deterministic call inside Dapr Workflow", "Breaks workflow replay determinism.", fix)


def _call_name(call: ast.Call) -> str:
    fn = call.func
    parts: List[str] = []
    while isinstance(fn, ast.Attribute):
        parts.append(fn.attr)
        fn = fn.value
    if isinstance(fn, ast.Name):
        parts.append(fn.id)
    return ".".join(reversed(parts))


def _decorator_name(dec: ast.expr) -> str:
    target = dec.func if isinstance(dec, ast.Call) else dec
    parts: List[str] = []
    while isinstance(target, ast.Attribute):
        parts.append(target.attr)
        target = target.value
    if isinstance(target, ast.Name):
        parts.append(target.id)
    return ".".join(reversed(parts))


def print_report(passed: bool, findings: List[CodeFinding], targets: List[str], as_json: bool = False) -> None:
    if as_json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in findings]}, indent=2))
        return
    crit = [f for f in findings if f.severity == "CRITICAL"]
    warn = [f for f in findings if f.severity == "WARNING"]
    print("# Dapr Application Code Validation Report\n")
    print(f"Target: {', '.join(targets)}")
    print(f"Found: {len(crit)} critical, {len(warn)} warnings\n")
    for title, bucket in (("Critical", crit), ("Warnings", warn)):
        if not bucket:
            continue
        print(f"## {title}")
        for f in bucket:
            print(f"- [{f.code}] `{f.location}` — {f.message}")
            print(f"  Why: {f.why}")
            print(f"  Fix: {f.fix}")
        print()
    print(f"Status: {'PASSED' if passed else 'BLOCKED'}")


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # 1. Clean Python workflow + async DaprClient + DurableAgent with subagent registered
        (root / "good_app.py").write_text(
            """
from datetime import timedelta
from fastapi import FastAPI
from dapr.clients.aio import DaprClient
from dapr.ext.workflow import WorkflowRuntime, DaprWorkflowContext, when_all
from dapr_agents import DurableAgent, tool
import dapr.ext.workflow as wf

app = FastAPI()
wfr = WorkflowRuntime()

@app.post("/job/{job_name}")
async def on_job(job_name: str):
    async with DaprClient() as client:
        await client.save_state("statestore", job_name, "done")
    return {"ok": True}

@wfr.workflow(name="clean_wf")
def clean_wf(ctx: DaprWorkflowContext, items: list):
    now = ctx.current_utc_datetime
    yield ctx.create_timer(timedelta(seconds=5))
    tasks = [ctx.call_activity("work", input=i) for i in items]
    res = yield when_all(tasks)
    return {"at": str(now), "res": res}

runtime = wf.WorkflowRuntime()
sub = DurableAgent(name="sub", role="Sub", goal="Help", instructions=["Be concise"], runtime=runtime)
sub.register(runtime)
lead = DurableAgent(name="lead", role="Lead", goal="Lead", instructions=["Delegate"], tools=[sub], runtime=runtime)
""",
            encoding="utf-8",
        )
        v_good = DaprCodeValidator()
        assert v_good.validate_paths([root / "good_app.py"]), f"Expected good_app.py to pass, got {v_good.findings}"
        assert len(v_good.findings) == 0, f"Expected 0 findings on good_app.py, got {v_good.findings}"

        # 1b. Pinned Dapr 1.17.3 repo with dapr-ext-workflow==1.17.3 MUST pass cleanly (0 findings)
        (root / "requirements-117.txt").write_text(
            "dapr==1.17.3\ndapr-ext-workflow==1.17.3\ndapr-ext-fastapi==1.17.3\n",
            encoding="utf-8",
        )
        v_117 = DaprCodeValidator()
        assert v_117.validate_paths([root / "requirements-117.txt"])
        assert len(v_117.findings) == 0, f"Expected pinned 1.17 deps to pass cleanly, got {v_117.findings}"

        # 2. Broken Python + requirements + C# workflow + yield-from helper + unordered set loop
        (root / "requirements.txt").write_text("dapr-ext-workflow>=0.5.0\ndiagrid[catalyst]\n", encoding="utf-8")
        (root / "bad_app.py").write_text(
            """
import time, uuid
from datetime import datetime
from fastapi import FastAPI
from dapr.clients import DaprClient
from dapr.ext.fastapi import DaprApp
from dapr.ext.workflow import WorkflowRuntime
from dapr_agents import AssistantAgent, DurableAgent

app = FastAPI()
dapr_app = DaprApp(app)
wfr = WorkflowRuntime()
OPENAI_API_KEY = "sk-1234567890abcdef"

@app.post("/api/job/{name}")
async def wrong_job(name: str):
    async with DaprClient() as c:
        await c.save_state("s", "k", "v")

@dapr_app.subscribe(pubsub="pubsub", topic="orders")
async def bad_sub(event: dict):
    try:
        raise RuntimeError("boom")
    except Exception:
        return {"status": "SUCCESS"}

def _helper_gen(ctx):
    for item in {"a", "b"}:
        yield ctx.call_activity("act", input=item)

@wfr.workflow(name="broken_wf")
def broken_wf(ctx, x: dict):
    t = datetime.now()
    u = uuid.uuid4()
    time.sleep(1)
    yield from _helper_gen(ctx)
    with DaprClient() as c:
        c.save_state("s", "k", "v")
    return (yield ctx.when_all([]))

unregistered = DurableAgent(name="u", role="R", instructions=["x"])
parent = DurableAgent(name="p", role="P", instructions=["y"], tools=[unregistered])
""",
            encoding="utf-8",
        )
        (root / "BadWorkflow.cs").write_text(
            """
using Dapr.Workflow;
public sealed class BadWorkflow : Workflow<string, string> {
    public override async Task<string> RunAsync(WorkflowContext context, string input) {
        var now = DateTime.UtcNow;
        await Task.Delay(1000);
        return now.ToString();
    }
}
""",
            encoding="utf-8",
        )

        v_bad = DaprCodeValidator()
        passed = v_bad.validate_paths([root / "requirements.txt", root / "bad_app.py", root / "BadWorkflow.cs"])
        codes = {f.code for f in v_bad.findings}
        assert not passed
        for expected in (
            "DPKG-001",
            "DPKG-002",
            "DPY-001",
            "DAG-001",
            "DAG-ORCH-006",
            "DAG-SEC-001",
            "DK8S-006",
            "DPS-SUB-001",
            "DWF-DET-001",
            "DWF-DET-002",
            "DWF-DET-003",
            "DWF-DET-004",
            "DWF-DET-005",
        ):
            assert expected in codes, f"Missing expected code {expected} in {codes}"

    print("PASS  validate_dapr_code.py self-test (AST, polyglot workflow determinism, SDK, and agent checks succeeded)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Dapr & Dapr Agents application code and dependencies.")
    parser.add_argument("paths", nargs="*", help="Files or directories to scan")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.print_help()
        return 1

    validator = DaprCodeValidator()
    passed = validator.validate_paths([Path(p) for p in args.paths])
    print_report(passed, validator.findings, args.paths, as_json=args.json)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
