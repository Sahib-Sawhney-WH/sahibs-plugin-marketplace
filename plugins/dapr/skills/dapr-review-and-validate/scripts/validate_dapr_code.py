#!/usr/bin/env python3
"""
Open-Source Dapr & Dapr Agents Code Validator (v3.3)
Zero-dependency static analyzer (Python AST + cross-file workflow call graph + polyglot .NET/TS/Go/Java + dependency manifests).

Detects:
  - DPKG-001/002: Retired `dapr-ext-*` / `flask-dapr` packages (on Dapr >=1.19) & proprietary `diagrid` / `Diagrid.AI` dependencies
  - DPY-001:      Python sync `from dapr.clients import DaprClient` used inside `async with DaprClient()`
  - DPY-002:      Hallucinated `dapr.clients.aio` import (`ModuleNotFoundError`; real module is `dapr.aio.clients`)
  - DPY-003:      Non-existent `DaprClient.converse(...)` call (`AttributeError`; real method is `converse_alpha2(...)`)
  - DAG-001:      Removed pre-1.0 `dapr-agents` APIs (`AssistantAgent`, `AgentService`, `DurableAgent.from_context`, `MCPToolProvider`, `VectorMemory`)
  - DAG-CFG-001:  Invalid `DurableAgent(approval=...)` (`TypeError`) or mutually exclusive `DurableAgent(llm=..., executor=...)` (`ValueError`)
  - DAG-ORCH-001: `AgentPubSubConfig` with identical `agent_topic` and `broadcast_topic` (self-broadcast infinite loop)
  - DAG-ORCH-006: `DurableAgent` subagent passed in `tools=[sub]` without `sub.register(runtime)`
  - DAG-HOOK-001: Non-deterministic clock/random/UUID/I/O calls inside `before_tool_call` hooks (`dapr-agents>=1.0.3`)
  - DAG-HOOK-002: `RequireApproval` returned inside `before_llm_call` / `after_llm_call` / `after_tool_call` hooks
  - DAG-TOOL-002: `@tool`-decorated function missing a Python docstring (`ToolError` at import time)
  - DAG-SEC-001:  Hardcoded LLM API keys (`sk-...`, `sk-ant-...`)
  - DWF-DET-001:  Non-deterministic clock/UUID/random/env calls inside workflow orchestrators (including cross-file `yield from` helpers)
  - DWF-DET-002:  Blocking/async sleep (`time.sleep`, `asyncio.sleep`, `Task.Delay`, `Thread.Sleep`) inside workflows
  - DWF-DET-003:  Direct network/file/DaprClient I/O inside workflow orchestrators
  - DWF-DET-004:  Invalid `ctx.when_all` / `ctx.when_any` method call in Python workflows
  - DWF-DET-005:  Unordered `set` iteration scheduling yielded tasks or non-deterministic `yield from` helpers
  - DWF-DET-006:  Unbounded `while True:` loop yielding workflow tasks without `ctx.continue_as_new(...)`
  - DWF-DET-007:  Un-timed, un-raced `yield ctx.wait_for_external_event(...)` that can hang workflow instances forever
  - DWF-DET-009:  `async def` Python workflow orchestrator (orchestrators must be synchronous `def` generators)
  - DWF-ACT-004:  `async def` calling synchronous `dapr.ext.workflow.DaprWorkflowClient` without `asyncio.to_thread`
  - DWF-CS-001:   .NET `Workflow<TIn, TOut>` constructor dependency injection (`DAPR1305` - inject into `WorkflowActivity` instead)
  - DWF-CS-002:   Obsolete no-op `WorkflowRuntimeOptions.MaxConcurrentWorkflows` / `MaxConcurrentActivities`
  - DWF-MGT-001:  .NET `GetWorkflowStateAsync` checked for `null` instead of `!state.Exists` (`DaprWorkflowClient` never returns `null`)
  - DK8S-006:     Prefixed Dapr Jobs callback route (`/api/job/...`, `/dapr/job/...`) instead of root `/job/{name}`
  - DPS-SUB-001:  Pub/Sub subscriber `except Exception:` returning `{"status": "SUCCESS"}` (silent message loss)
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "bin", "obj", "dist", "build"}
CODE_EXTENSIONS = {".py", ".cs", ".ts", ".js", ".go", ".java", ".toml", ".txt", ".csproj"}

HARDCODED_KEY_RE = re.compile(
    r"""(?:api_key|OPENAI_API_KEY|ANTHROPIC_API_KEY)\s*=\s*["'](sk-[A-Za-z0-9_-]{8,})["']"""
)
PRE_V1_AGENT_SYMBOLS = {
    "AssistantAgent": "Use `DurableAgent` + `AgentRunner` in `dapr-agents` v1.x.",
    "AgentService": "Use `AgentRunner().serve(agent, port=...)` in `dapr-agents` v1.x.",
    "MCPToolProvider": "Use declarative `kind: MCPServer` (`dapr-agents>=1.0.4`, Dapr 1.18+) or `MCPClient` (`dapr_agents.tool.mcp`).",
    "VectorMemory": "Use `ConversationDaprStateMemory` (`dapr_agents.memory`) or a Dapr tool.",
    "ElevenLabsClient": "Use `ElevenLabsSpeechClient` (`from dapr_agents.llm.elevenlabs import ElevenLabsSpeechClient`) in `dapr-agents` v1.x.",
}
PRE_V1_AGENT_IMPORT_ONLY_SYMBOLS = {
    "Agent": "Use `DurableAgent` in `dapr-agents` v1.x (`Agent` was removed in 1.0).",
    "task": "Removed pre-1.0 `@task` decorator; use `@tool` (`dapr_agents`) or `@wfr.activity` (`dapr.ext.workflow`).",
}
RETIRED_PY_EXT_PACKAGES = (
    ("dapr-ext-workflow", "dapr[workflow]>=1.19.0"),
    ("dapr-ext-fastapi", "dapr[fastapi]>=1.19.0"),
    ("dapr-ext-grpc", "dapr[grpc]>=1.19.0"),
    ("dapr-ext-langgraph", "dapr[langgraph]>=1.19.0"),
    ("dapr-ext-strands", "dapr[strands]>=1.19.0"),
    ("flask-dapr", "dapr[flask]>=1.19.0"),
)
PREFIXXED_JOB_ROUTE_RE = re.compile(
    r"""(?:\.\s*(?:post|MapPost|Post)\s*\(\s*["'])(/[A-Za-z0-9_-]+/job/[^"']*)["']"""
)
WORKFLOW_CTX_TYPES = {"DaprWorkflowContext", "OrchestrationContext", "WorkflowActivityContext"}
ORCHESTRATOR_CTX_TYPES = {"DaprWorkflowContext", "OrchestrationContext"}
ORCHESTRATOR_CTX_METHODS = {
    "call_activity",
    "call_child_workflow",
    "call_sub_orchestrator",
    "create_timer",
    "wait_for_external_event",
    "continue_as_new",
    "current_utc_datetime",
    "is_replaying",
    "set_custom_status",
    "new_guid",
}
SYNC_WF_CLIENT_METHODS = {
    "schedule_new_workflow",
    "get_workflow_state",
    "wait_for_workflow_start",
    "wait_for_workflow_completion",
    "raise_workflow_event",
    "terminate_workflow",
    "pause_workflow",
    "resume_workflow",
    "purge_workflow",
}


@dataclass
class CodeFinding:
    code: str
    severity: str  # CRITICAL | WARNING | SUGGESTION
    location: str
    message: str
    why: str
    fix: str


@dataclass
class _PyFileIndex:
    path: Path
    tree: ast.Module
    functions: Dict[str, ast.FunctionDef | ast.AsyncFunctionDef]
    import_from_raw: List[Tuple[int, str, str, str]]  # (level, module, orig_name, local_alias)
    import_mod_raw: List[Tuple[str, str]]  # (module, local_alias)
    resolved_symbols: Dict[str, Tuple[Path, str]]
    resolved_modules: Dict[str, Path]


def _matches_exclude(filepath: Path, excludes: Sequence[str]) -> bool:
    if not excludes:
        return False
    norm = filepath.as_posix()
    parts = set(filepath.parts)
    for pat in excludes:
        clean = pat.strip().replace("\\", "/").strip("/")
        if not clean:
            continue
        if clean in parts or f"/{clean}/" in f"/{norm}/" or norm.endswith(f"/{clean}") or fnmatch.fnmatch(norm, pat):
            return True
    return False


class DaprCodeValidator:
    def __init__(self, excludes: Sequence[str] = ()) -> None:
        self.excludes = tuple(excludes)
        self.findings: List[CodeFinding] = []
        self._py_index: Dict[Path, _PyFileIndex] = {}
        self._visited_wf_fns: Set[Tuple[Path, str]] = set()

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(CodeFinding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                if not _matches_exclude(p, self.excludes):
                    files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if not _matches_exclude(item, self.excludes) and (
                            item.suffix.lower() in CODE_EXTENSIONS or item.name == "package.json"
                        ):
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Target file/folder missing.", "Pass an existing path.")

        self._py_index.clear()
        self._visited_wf_fns.clear()
        self._build_python_cross_file_index([f for f in files if f.suffix.lower() == ".py" and f.name != "validate_dapr_code.py"])

        for f in files:
            self._validate_file(f)

        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _build_python_cross_file_index(self, py_files: Sequence[Path]) -> None:
        if not py_files:
            return
        module_map: Dict[str, Path] = {}
        resolved_paths = [f.resolve() for f in py_files]

        for orig_path, abs_path in zip(py_files, resolved_paths):
            try:
                text = orig_path.read_text(encoding="utf-8")
                tree = ast.parse(text, filename=str(orig_path))
            except Exception:  # noqa: BLE001
                continue

            funcs: Dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
            import_from_raw: List[Tuple[int, str, str, str]] = []
            import_mod_raw: List[Tuple[str, str]] = []

            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    funcs[node.name] = node
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    for alias in node.names:
                        import_from_raw.append((node.level or 0, mod, alias.name, alias.asname or alias.name))
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        bound = alias.asname or alias.name.split(".")[0]
                        import_mod_raw.append((alias.name, bound))

            self._py_index[orig_path] = _PyFileIndex(
                path=orig_path,
                tree=tree,
                functions=funcs,
                import_from_raw=import_from_raw,
                import_mod_raw=import_mod_raw,
                resolved_symbols={},
                resolved_modules={},
            )

            # Register candidate dotted module keys (from stem upwards across parent folders)
            parts = list(abs_path.with_suffix("").parts)
            if parts and parts[-1] == "__init__":
                parts = parts[:-1]
            for tail_len in range(1, min(len(parts), 6) + 1):
                dotted = ".".join(parts[-tail_len:])
                module_map.setdefault(dotted, orig_path)

        for orig_path, info in self._py_index.items():
            abs_dir = orig_path.resolve().parent
            for level, mod, orig_name, local_alias in info.import_from_raw:
                target_file: Optional[Path] = None
                if level > 0:
                    base = abs_dir
                    for _ in range(level - 1):
                        base = base.parent
                    rel_parts = mod.split(".") if mod else []
                    cand_py = base.joinpath(*rel_parts).with_suffix(".py")
                    cand_init = base.joinpath(*rel_parts, "__init__.py")
                    for cand in (cand_py, cand_init):
                        for indexed_path in self._py_index:
                            if indexed_path.resolve() == cand:
                                target_file = indexed_path
                                break
                        if target_file is not None:
                            break
                elif mod:
                    target_file = module_map.get(mod)
                    if target_file is None:
                        # Handle `from pkg import submod`
                        target_mod = module_map.get(f"{mod}.{orig_name}")
                        if target_mod is not None:
                            info.resolved_modules[local_alias] = target_mod
                if target_file is not None:
                    info.resolved_symbols[local_alias] = (target_file, orig_name)

            for mod_name, local_alias in info.import_mod_raw:
                target_file = module_map.get(mod_name)
                if target_file is not None and "." not in mod_name or (target_file is not None and local_alias != mod_name.split(".")[0]):
                    info.resolved_modules[local_alias] = target_file
                elif target_file is not None:
                    info.resolved_modules[mod_name] = target_file

    def _validate_file(self, filepath: Path) -> None:
        if filepath.name == "validate_dapr_code.py":
            return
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
            self._check_js_deps(filepath, text)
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

    def _check_js_deps(self, filepath: Path, text: str) -> None:
        try:
            pkg_doc = json.loads(text)
        except Exception:  # noqa: BLE001
            return
        if not isinstance(pkg_doc, dict):
            return
        all_deps: Dict[str, str] = {}
        for section in ("dependencies", "devDependencies"):
            sec_obj = pkg_doc.get(section)
            if isinstance(sec_obj, dict):
                for k, v in sec_obj.items():
                    all_deps[str(k)] = str(v)
        dapr_js_ver = all_deps.get("@dapr/dapr", "")
        is_modern_dapr_js = bool(re.search(r"\b3\.(?:19|[2-9]\d)\b", dapr_js_ver))
        for dep_name in all_deps:
            if dep_name == "@dapr/durabletask-js":
                self.add(
                    "DPKG-001",
                    "CRITICAL" if is_modern_dapr_js else "WARNING",
                    f"{filepath}:1",
                    "`@dapr/durabletask-js` is retired in `@dapr/dapr` >= 3.19.0",
                    "`@dapr/dapr` 3.19+ ships a native built-in workflow runtime and removed `@dapr/durabletask-js`.",
                    "Remove `@dapr/durabletask-js` and use `WorkflowRuntime` / `DaprWorkflowClient` from `@dapr/dapr >= 3.19.0`.",
                )
            elif dep_name.startswith("@diagrid/"):
                self.add(
                    "DPKG-002",
                    "WARNING",
                    f"{filepath}:1",
                    f"Proprietary `{dep_name}` dependency detected in `package.json`",
                    "Introduces vendor lock-in when open-source CNCF `@dapr/dapr` provides native APIs.",
                    "Use official open-source `@dapr/dapr` packages.",
                )

    def _check_python_deps(self, filepath: Path, text: str) -> None:
        pinned_minor: Optional[int] = None
        has_legacy_durabletask_pin = False
        for raw_line in text.splitlines():
            clean = raw_line.split("#", 1)[0]
            m = re.search(r"""(?:^|["'\s])dapr(?:\[[A-Za-z0-9_,-]+\])?\s*(?:==|~=|>=|<=|>|<)\s*1\.(\d+)""", clean)
            if m:
                pinned_minor = int(m.group(1))
                break
            if re.search(r"""\bdurabletask-dapr\s*(?:==|~=|<=|<)\s*0\.(?:1[0-8]|[0-9])\b""", clean):
                has_legacy_durabletask_pin = True

        for idx, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.split("#", 1)[0].strip()
            for retired, extra in RETIRED_PY_EXT_PACKAGES:
                if re.search(rf"\b{re.escape(retired)}\b", line):
                    ext_1x_minor = re.search(rf"{re.escape(retired)}\s*(?:==|~=|<=)\s*1\.(\d+)", line)
                    if (pinned_minor is not None and pinned_minor < 19) or has_legacy_durabletask_pin:
                        continue
                    if ext_1x_minor and int(ext_1x_minor.group(1)) < 19:
                        continue
                    is_pre_1_0_ext = bool(re.search(rf"{re.escape(retired)}\s*(?:==|>=|~=)\s*0\.", line))
                    severity = "CRITICAL" if (pinned_minor is not None and pinned_minor >= 19) or is_pre_1_0_ext else "WARNING"
                    self.add(
                        "DPKG-001",
                        severity,
                        f"{filepath}:{idx}",
                        f"Standalone `{retired}` declared (folded into `{extra}` in Dapr 1.19+)",
                        f"`{retired}` was merged into `{extra}` starting in Dapr 1.19.0 (keep `{retired}` only when pinning `dapr<1.19`).",
                        f"For Dapr 1.19+, replace `{retired}` with `\"{extra}\"` (after `pip uninstall {retired}`, run `pip install --force-reinstall --no-deps dapr`); if targeting Dapr 1.15-1.18, pin `dapr==1.17.x` / `{retired}==1.17.x` explicitly.",
                    )
            if re.search(r"""(?:^|["'\s])diagrid(?:\[|[><=~!\s"']|$)""", line):
                self.add(
                    "DPKG-002",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Proprietary `diagrid` Python package detected",
                    "Locks code to BUSL-1.1 commercial Catalyst wrappers instead of open-source CNCF Dapr.",
                    "Use `\"dapr[workflow,fastapi]>=1.19.0\"` and open-source `dapr-agents>=1.0.0` (`>=1.1.0` recommended on Dapr 1.19+).",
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

        indexed = self._py_index.get(filepath)
        if indexed is not None:
            tree = indexed.tree
            all_functions = indexed.functions
        else:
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
            all_functions = {
                n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            }

        sync_dapr_client_aliases: Set[str] = set()
        dapr_client_aliases: Set[str] = set()
        dapr_client_vars: Set[str] = set()
        sync_wf_client_aliases: Set[str] = set()
        async_wf_client_aliases: Set[str] = set()
        sync_wf_client_vars: Set[str] = set()
        dapr_agent_tool_aliases: Set[str] = set()
        dapr_agent_call_aliases: Set[str] = set()
        durable_agent_vars: Set[str] = set()
        registered_agent_vars: Set[str] = set()
        registered_workflow_fns: Set[str] = set()
        before_tool_hook_fns: Set[str] = set()
        non_approval_hook_fns: Set[str] = set()
        subagent_tool_usages: List[Tuple[str, int]] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "dapr.clients.aio" or alias.name.startswith("dapr.clients.aio."):
                        self.add(
                            "DPY-002",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            f"Hallucinated module `{alias.name}` imported",
                            "`dapr.clients.aio` does not exist in `dapr/python-sdk` and raises `ModuleNotFoundError` at runtime.",
                            "Import `from dapr.aio.clients import DaprClient` (or `from dapr.ext.workflow.aio import DaprWorkflowClient` for 1.19+ async workflows).",
                        )

            if isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "dapr.clients.aio" or mod.startswith("dapr.clients.aio."):
                    self.add(
                        "DPY-002",
                        "CRITICAL",
                        f"{filepath}:{node.lineno}",
                        f"Hallucinated module `{mod}` imported",
                        "`dapr.clients.aio` does not exist in `dapr/python-sdk` and raises `ModuleNotFoundError` at runtime.",
                        "Replace `from dapr.clients.aio import DaprClient` with `from dapr.aio.clients import DaprClient`.",
                    )
                for alias in node.names:
                    bound = alias.asname or alias.name
                    if mod == "dapr.clients" and alias.name == "DaprClient":
                        sync_dapr_client_aliases.add(bound)
                        dapr_client_aliases.add(bound)
                    elif mod in {"dapr.aio.clients", "dapr.clients.aio"} and alias.name == "DaprClient":
                        dapr_client_aliases.add(bound)
                    elif mod == "dapr.ext.workflow.aio" and alias.name == "DaprWorkflowClient":
                        async_wf_client_aliases.add(bound)
                    elif mod in {"dapr.ext.workflow", "dapr.ext.workflow.dapr_workflow_client"} and alias.name == "DaprWorkflowClient":
                        sync_wf_client_aliases.add(bound)
                    elif mod.startswith("dapr_agents") and alias.name == "tool":
                        dapr_agent_tool_aliases.add(bound)
                    elif mod.startswith("dapr_agents") and alias.name in {"call_agent", "trigger_agent"}:
                        dapr_agent_call_aliases.add(bound)
                    if mod.startswith("dapr_agents") and (alias.name in PRE_V1_AGENT_SYMBOLS or alias.name in PRE_V1_AGENT_IMPORT_ONLY_SYMBOLS):
                        fix_hint = PRE_V1_AGENT_SYMBOLS.get(alias.name) or PRE_V1_AGENT_IMPORT_ONLY_SYMBOLS[alias.name]
                        self.add(
                            "DAG-001",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            f"Removed pre-1.0 symbol `{alias.name}` imported from `{mod}`",
                            f"`{alias.name}` does not exist in `dapr-agents` v1.x and raises `ImportError`.",
                            fix_hint,
                        )

            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                cname = _call_name(node.value)
                if cname in dapr_client_aliases or cname in {"dapr.clients.DaprClient", "dapr.aio.clients.DaprClient"}:
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name):
                            dapr_client_vars.add(tgt.id)
                if (
                    cname in sync_wf_client_aliases
                    or (cname.endswith("DaprWorkflowClient") and cname not in async_wf_client_aliases and not cname.endswith("aio.DaprWorkflowClient"))
                ):
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name):
                            sync_wf_client_vars.add(tgt.id)
                if cname in {"DurableAgent", "agents.DurableAgent"}:
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name):
                            durable_agent_vars.add(tgt.id)
                    for kw in node.value.keywords:
                        if kw.arg == "tools" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            for elt in kw.value.elts:
                                if isinstance(elt, ast.Name):
                                    subagent_tool_usages.append((elt.id, node.lineno))

            if isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    if isinstance(item.context_expr, ast.Call):
                        cname = _call_name(item.context_expr)
                        if cname in dapr_client_aliases and isinstance(item.optional_vars, ast.Name):
                            dapr_client_vars.add(item.optional_vars.id)
                        if isinstance(node, ast.AsyncWith) and cname in sync_dapr_client_aliases:
                            self.add(
                                "DPY-001",
                                "CRITICAL",
                                f"{filepath}:{node.lineno}",
                                f"Synchronous `{cname}` from `dapr.clients` used inside `async with`",
                                "Raises `TypeError: 'DaprClient' object does not support the asynchronous context manager protocol` at runtime.",
                                "Import `from dapr.aio.clients import DaprClient` for async code.",
                            )

            if isinstance(node, ast.Attribute) and node.attr == "ROUND_ROBIN" and _expr_name(node.value).endswith("OrchestrationMode"):
                self.add(
                    "DAG-001",
                    "CRITICAL",
                    f"{filepath}:{node.lineno}",
                    "`OrchestrationMode.ROUND_ROBIN` does not exist in `dapr-agents` v1.x",
                    "The enum member in `dapr_agents.agents.configs.OrchestrationMode` is `ROUNDROBIN` (no underscore); `ROUND_ROBIN` raises `AttributeError`.",
                    "Use `OrchestrationMode.ROUNDROBIN`.",
                )

            if isinstance(node, ast.Call):
                cname = _call_name(node)
                if cname in dapr_agent_call_aliases or cname in {
                    "dapr_agents.workflow.utils.core.call_agent",
                    "dapr_agents.workflow.utils.core.trigger_agent",
                }:
                    has_var_kwargs = any(kw.arg is None for kw in node.keywords)
                    kw_names = {kw.arg for kw in node.keywords if kw.arg}
                    if not has_var_kwargs and "app_id" not in kw_names and "registry" not in kw_names:
                        self.add(
                            "DAG-WF-001",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            f"`{cname}(...)` omits both `app_id=` and `registry=`",
                            "`call_agent` and `trigger_agent` in `dapr-agents` require either `app_id=\"<target-dapr-app-id>\"` or `registry=AgentRegistryConfig(...)` and raise `ValueError` at runtime when both are omitted.",
                            "Pass `app_id=\"<specialist-app-id>\"` (recommended for cross-service workflows) or `registry=AgentRegistryConfig(store=...)`.",
                        )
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
                if cname in {"DurableAgent", "agents.DurableAgent"}:
                    kw_names = {kw.arg for kw in node.keywords if kw.arg}
                    if "approval" in kw_names:
                        self.add(
                            "DAG-CFG-001",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            "`DurableAgent(approval=...)` does not accept a top-level `approval` keyword",
                            "Raises `TypeError` at agent initialization.",
                            "Pass `execution=AgentExecutionConfig(approval=AgentApprovalConfig(...))`.",
                        )
                    if "llm" in kw_names and "executor" in kw_names:
                        self.add(
                            "DAG-CFG-001",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            "`DurableAgent` passed both `llm=` and `executor=`",
                            "`llm` and `executor` are mutually exclusive on `DurableAgent` and raise `ValueError`.",
                            "Configure either `llm=...` (standard `DurableAgent` LLM loop) or `executor=...` (e.g. `ClaudeAgentExecutor`), not both.",
                        )

                if cname in {"AgentPubSubConfig", "configs.AgentPubSubConfig"}:
                    topics = {
                        kw.arg: kw.value.value
                        for kw in node.keywords
                        if kw.arg in {"agent_topic", "broadcast_topic"}
                        and isinstance(kw.value, ast.Constant)
                        and isinstance(kw.value.value, str)
                    }
                    if (
                        "agent_topic" in topics
                        and "broadcast_topic" in topics
                        and topics["agent_topic"] == topics["broadcast_topic"]
                    ):
                        self.add(
                            "DAG-ORCH-001",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            f"`AgentPubSubConfig` sets identical `agent_topic` and `broadcast_topic` (`\"{topics['agent_topic']}\"`) ",
                            "Causes the agent to consume its own broadcast messages in an infinite Pub/Sub loop.",
                            "Use distinct topic names for `agent_topic` (direct inbox) and `broadcast_topic` (shared team bus).",
                        )

                if isinstance(node.func, ast.Attribute) and node.func.attr == "converse" and isinstance(node.func.value, ast.Name):
                    if node.func.value.id in dapr_client_vars:
                        self.add(
                            "DPY-003",
                            "CRITICAL",
                            f"{filepath}:{node.lineno}",
                            f"`{node.func.value.id}.converse(...)` does not exist on `DaprClient`",
                            "Python `DaprClient` exposes `converse_alpha2(...)` (no `.converse(...)` method exists; raises `AttributeError`).",
                            "Call `converse_alpha2(name=..., inputs=[conversation.ConversationInputAlpha2(...)])`.",
                        )

                if isinstance(node.func, ast.Attribute) and node.func.attr == "register" and isinstance(node.func.value, ast.Name):
                    registered_agent_vars.add(node.func.value.id)

                # Track imperative `wfr.register_workflow(my_wf)` / `register_orchestrator(my_wf)`
                if cname.endswith(("register_workflow", "register_orchestrator")) or cname in {
                    "register_workflow",
                    "register_orchestrator",
                }:
                    if node.args and isinstance(node.args[0], ast.Name):
                        registered_workflow_fns.add(node.args[0].id)
                    for kw in node.keywords:
                        if kw.arg in {"wf", "workflow", "fn", "orchestrator"} and isinstance(kw.value, ast.Name):
                            registered_workflow_fns.add(kw.value.id)

                # Track `Hooks(...)`
                if cname == "Hooks" or cname.endswith(".Hooks"):
                    for kw in node.keywords:
                        if kw.arg == "before_tool_call" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            for elt in kw.value.elts:
                                if isinstance(elt, ast.Name):
                                    before_tool_hook_fns.add(elt.id)
                        elif kw.arg in {"before_llm_call", "after_llm_call", "after_tool_call"} and isinstance(kw.value, (ast.List, ast.Tuple)):
                            for elt in kw.value.elts:
                                if isinstance(elt, ast.Name):
                                    non_approval_hook_fns.add(elt.id)

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._check_python_function(
                    filepath,
                    node,
                    all_functions,
                    registered_workflow_fns,
                    before_tool_hook_fns,
                    non_approval_hook_fns,
                    dapr_agent_tool_aliases,
                    sync_wf_client_vars,
                    async_wf_client_aliases,
                )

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

    def _is_python_workflow_orchestrator(
        self,
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        registered_workflow_fns: Set[str],
    ) -> bool:
        # 1. Explicit `@workflow` / `@wfr.workflow` / `@versioned_workflow` decorator
        for dec in fn.decorator_list:
            dname = _decorator_name(dec)
            if dname in {"workflow", "versioned_workflow"} or dname.endswith((".workflow", ".versioned_workflow")):
                return True
            if dname == "activity" or dname.endswith(".activity"):
                return False

        # 2. Imperative `runtime.register_workflow(fn)` registration
        if fn.name in registered_workflow_fns:
            return True

        if not fn.args.args:
            return False

        first_arg = fn.args.args[0]
        ann_name = _annotation_tail(first_arg.annotation)

        # Explicitly annotated activity (`WorkflowActivityContext`) is NOT an orchestrator
        if ann_name == "WorkflowActivityContext":
            return False

        # 3. First parameter annotated as `DaprWorkflowContext` or `OrchestrationContext`
        if ann_name in ORCHESTRATOR_CTX_TYPES:
            return True

        # 4. Decorator-free generator orchestrators (`def wf(ctx, ...): yield ctx.call_activity(...)`)
        has_yield = any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in ast.walk(fn))
        if has_yield:
            ctx_name = first_arg.arg
            for sub in ast.walk(fn):
                if (
                    isinstance(sub, ast.Attribute)
                    and isinstance(sub.value, ast.Name)
                    and sub.value.id == ctx_name
                    and sub.attr in ORCHESTRATOR_CTX_METHODS
                ):
                    return True

        return False

    def _check_python_function(
        self,
        filepath: Path,
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        all_functions: Dict[str, ast.FunctionDef | ast.AsyncFunctionDef],
        registered_workflow_fns: Set[str],
        before_tool_hook_fns: Set[str],
        non_approval_hook_fns: Set[str],
        dapr_agent_tool_aliases: Set[str],
        sync_wf_client_vars: Set[str],
        async_wf_client_aliases: Set[str],
    ) -> None:
        is_subscriber = False
        is_before_tool_hook = fn.name in before_tool_hook_fns
        is_non_approval_hook = fn.name in non_approval_hook_fns
        is_agent_tool = False

        for dec in fn.decorator_list:
            dname = _decorator_name(dec)
            if dname.endswith(".subscribe"):
                is_subscriber = True
            if dname == "before_tool_call" or dname.endswith(".before_tool_call"):
                is_before_tool_hook = True
            if dname in {"before_llm_call", "after_llm_call", "after_tool_call"} or dname.endswith(
                (".before_llm_call", ".after_llm_call", ".after_tool_call")
            ):
                is_non_approval_hook = True
            if dname in dapr_agent_tool_aliases or dname in {"dapr_agents.tool", "dapr_agents.tool.tool"}:
                is_agent_tool = True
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

        if is_agent_tool and not ast.get_docstring(fn):
            self.add(
                "DAG-TOOL-002",
                "CRITICAL",
                f"{filepath}:{fn.lineno}",
                f"`@tool` function `{fn.name}` is missing a docstring",
                "`dapr-agents` `ToolHelper.check_docstring` raises `ToolError` at import time if a `@tool` function has no docstring.",
                f"Add a concise docstring to `def {fn.name}(...)` describing what the tool does.",
            )

        if self._is_python_workflow_orchestrator(fn, registered_workflow_fns):
            self._check_python_workflow_body(filepath, fn, all_functions)

        if is_before_tool_hook:
            self._check_before_tool_hook_body(filepath, fn)

        if is_non_approval_hook:
            self._check_non_approval_hook_body(filepath, fn)

        if is_subscriber:
            self._check_python_subscriber_body(filepath, fn)

        if isinstance(fn, ast.AsyncFunctionDef):
            self._check_async_sync_wf_client(filepath, fn, sync_wf_client_vars, async_wf_client_aliases)

    def _check_before_tool_hook_body(self, filepath: Path, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for sub in ast.walk(fn):
            if not isinstance(sub, ast.Call):
                continue
            cname = _call_name(sub)
            if (
                cname
                in {
                    "datetime.now",
                    "datetime.utcnow",
                    "datetime.datetime.now",
                    "datetime.datetime.utcnow",
                    "time.time",
                    "uuid.uuid4",
                    "uuid4",
                    "time.sleep",
                    "asyncio.sleep",
                    "DaprClient",
                    "open",
                }
                or cname.startswith(("random.", "requests.", "httpx.", "aiohttp.", "urllib.request."))
            ):
                self.add(
                    "DAG-HOOK-001",
                    "CRITICAL",
                    f"{filepath}:{sub.lineno}",
                    f"Non-deterministic call `{cname}(...)` inside `before_tool_call` hook `{fn.name}`",
                    "`before_tool_call` executes directly inside the `DurableAgent` workflow orchestrator body (`dapr-agents>=1.0.3`), so non-deterministic calls or I/O break replay.",
                    "Keep `before_tool_call` pure/deterministic; move I/O into `before_llm_call` or a workflow activity.",
                )

    def _check_non_approval_hook_body(self, filepath: Path, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for sub in ast.walk(fn):
            if isinstance(sub, ast.Call) and _call_name(sub).endswith("RequireApproval"):
                self.add(
                    "DAG-HOOK-002",
                    "CRITICAL",
                    f"{filepath}:{sub.lineno}",
                    f"`RequireApproval(...)` used inside non-`before_tool_call` hook `{fn.name}`",
                    "`RequireApproval` is only supported in `before_tool_call` (raises an error in `before_llm_call` and is ignored in `after_*` hooks).",
                    "Move `RequireApproval(...)` into a `before_tool_call` hook and configure `AgentExecutionConfig(approval=AgentApprovalConfig(...))`.",
                )

    def _check_async_sync_wf_client(
        self,
        filepath: Path,
        fn: ast.AsyncFunctionDef,
        sync_wf_client_vars: Set[str],
        async_wf_client_aliases: Set[str],
    ) -> None:
        for sub in ast.walk(fn):
            if isinstance(sub, ast.Call) and _call_name(sub).endswith(("to_thread", "run_in_executor")):
                return

        for sub in ast.walk(fn):
            if not isinstance(sub, ast.Call) or not isinstance(sub.func, ast.Attribute):
                continue
            if sub.func.attr not in SYNC_WF_CLIENT_METHODS:
                continue
            is_sync_wf_client = False
            if isinstance(sub.func.value, ast.Name) and sub.func.value.id in sync_wf_client_vars:
                is_sync_wf_client = True
            elif isinstance(sub.func.value, ast.Call):
                 inline_name = _call_name(sub.func.value)
                 if (
                     inline_name.endswith("DaprWorkflowClient")
                     and inline_name not in async_wf_client_aliases
                     and not inline_name.endswith("aio.DaprWorkflowClient")
                 ):
                     is_sync_wf_client = True
            if is_sync_wf_client:
                self.add(
                    "DWF-ACT-004",
                    "WARNING",
                    f"{filepath}:{sub.lineno}",
                    f"Synchronous `DaprWorkflowClient.{sub.func.attr}(...)` called directly inside `async def {fn.name}`",
                    "`dapr.ext.workflow.DaprWorkflowClient` uses synchronous gRPC calls that block the asyncio event loop under load.",
                    "Import `from dapr.ext.workflow.aio import DaprWorkflowClient` (Dapr 1.19+) and `await` it, or wrap sync calls in `await asyncio.to_thread(...)` (Dapr 1.15-1.18).",
                )
                return

    def _resolve_yield_from_target(
        self,
        filepath: Path,
        callee_name: str,
        local_functions: Dict[str, ast.FunctionDef | ast.AsyncFunctionDef],
    ) -> Optional[Tuple[Path, ast.FunctionDef | ast.AsyncFunctionDef, Dict[str, ast.FunctionDef | ast.AsyncFunctionDef]]]:
        if callee_name in local_functions:
            return filepath, local_functions[callee_name], local_functions

        info = self._py_index.get(filepath)
        if info is None:
            return None

        if callee_name in info.resolved_symbols:
            target_path, orig_fn_name = info.resolved_symbols[callee_name]
            target_info = self._py_index.get(target_path)
            if target_info and orig_fn_name in target_info.functions:
                return target_path, target_info.functions[orig_fn_name], target_info.functions

        if "." in callee_name:
            mod_prefix, fn_tail = callee_name.rsplit(".", 1)
            target_path = info.resolved_modules.get(mod_prefix)
            if target_path is not None:
                target_info = self._py_index.get(target_path)
                if target_info and fn_tail in target_info.functions:
                    return target_path, target_info.functions[fn_tail], target_info.functions

        return None

    def _check_python_workflow_body(
        self,
        filepath: Path,
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        all_functions: Dict[str, ast.FunctionDef | ast.AsyncFunctionDef],
    ) -> None:
        visit_key = (filepath.resolve(), fn.name)
        if visit_key in self._visited_wf_fns:
            return
        self._visited_wf_fns.add(visit_key)
        ctx_param = fn.args.args[0].arg if fn.args.args else "ctx"

        if isinstance(fn, ast.AsyncFunctionDef):
            self.add(
                "DWF-DET-009",
                "CRITICAL",
                f"{filepath}:{fn.lineno}",
                f"Workflow orchestrator `{fn.name}` declared with `async def`",
                "Python Dapr Workflow orchestrators must be synchronous `def` generator functions (`yield`); `async def` returns a coroutine that fails worker replay (`async def` is only supported on `@wfr.activity`).",
                f"Change `async def {fn.name}(...)` to synchronous `def {fn.name}(...)` and use `yield` for workflow tasks.",
            )

        for sub in ast.walk(fn):
            if isinstance(sub, ast.YieldFrom) and isinstance(sub.value, ast.Call):
                hname = _call_name(sub.value)
                resolved = self._resolve_yield_from_target(filepath, hname, all_functions)
                if resolved is not None:
                    target_path, target_fn, target_funcs = resolved
                    self._check_python_workflow_body(target_path, target_fn, target_funcs)

            # DWF-DET-006: Unbounded `while True:` polling/eternal loop without `continue_as_new`
            if isinstance(sub, ast.While) and isinstance(sub.test, ast.Constant) and sub.test.value is True:
                has_yield_in_loop = any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in ast.walk(sub))
                has_continue_as_new = any(
                    isinstance(n, ast.Call) and _call_name(n).endswith("continue_as_new")
                    for n in ast.walk(sub)
                )
                has_exit = any(isinstance(n, (ast.Break, ast.Return, ast.Raise)) for n in ast.walk(sub))
                has_timer_or_event_wait = any(
                    isinstance(n, ast.Call) and _call_name(n).endswith(("create_timer", "wait_for_external_event"))
                    for n in ast.walk(sub)
                )
                if has_yield_in_loop and not has_continue_as_new and (not has_exit or has_timer_or_event_wait):
                    self.add(
                        "DWF-DET-006",
                        "WARNING",
                        f"{filepath}:{sub.lineno}",
                        f"Unbounded `while True:` loop in workflow `{fn.name}` without `continue_as_new`",
                        "Every loop iteration appends events to workflow history; eternal or timer-polling `while True:` loops grow replay history without bound.",
                        f"Bound the loop (`for _ in range(max_attempts):`) or checkpoint periodically via `{ctx_param}.continue_as_new(state)`.",
                    )

            # DWF-DET-007: Direct `yield ctx.wait_for_external_event(...)` with neither `timeout=` nor `when_any` race
            if isinstance(sub, ast.Yield) and isinstance(sub.value, ast.Call):
                ycall = sub.value
                if _call_name(ycall) == f"{ctx_param}.wait_for_external_event":
                    has_pos_timeout = len(ycall.args) >= 2 and not (
                        isinstance(ycall.args[1], ast.Constant) and ycall.args[1].value is None
                    )
                    has_kw_timeout = any(
                        kw.arg == "timeout" and not (isinstance(kw.value, ast.Constant) and kw.value.value is None)
                        for kw in ycall.keywords
                    )
                    if not has_pos_timeout and not has_kw_timeout:
                        self.add(
                            "DWF-DET-007",
                            "WARNING",
                            f"{filepath}:{ycall.lineno}",
                            f"`yield {ctx_param}.wait_for_external_event(...)` in `{fn.name}` has no timeout or timer race",
                            "If the external event is never delivered, the workflow instance stays `RUNNING` in state storage indefinitely.",
                            f"Pass `timeout=timedelta(hours=24)` (`yield {ctx_param}.wait_for_external_event(..., timeout=...)`, Dapr 1.19+) or race against `{ctx_param}.create_timer(...)` with `when_any(...)`.",
                        )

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

            if isinstance(sub, ast.Subscript) and _expr_name(sub.value) == "os.environ":
                self.add(
                    "DWF-DET-001",
                    "CRITICAL",
                    f"{filepath}:{sub.lineno}",
                    f"Non-deterministic `os.environ[...]` read inside workflow `{fn.name}`",
                    "Environment variables can change across pod restarts or rolling deploys, breaking workflow replay determinism.",
                    "Pass configuration through workflow input or read inside an activity.",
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
                "os.environ.get",
            } or cname.startswith("random."):
                self.add(
                    "DWF-DET-001",
                    "CRITICAL",
                    loc,
                    f"Non-deterministic `{cname}()` inside workflow `{fn.name}`",
                    "Workflow orchestrators replay from history; wall-clock, random, UUID, or env reads diverge on replay (`NonDeterministicWorkflowError`).",
                    f"Use `{ctx_param}.current_utc_datetime` for time, `{ctx_param}.new_guid()` for deterministic GUIDs, or move `{cname}()` into an activity.",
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
                    f"Move `{cname}(...)` into an activity and invoke via `yield {ctx_param}.call_activity(...)`.",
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
                "Use `app.MapPost(\"/job/{jobName}\", ...)` (or `app.MapDaprScheduledJobHandler(...)`).",
            )

        # Obsolete WorkflowRuntimeOptions properties & GetWorkflowStateAsync null check trap
        wf_state_vars: Set[str] = set()
        for idx, raw_line in enumerate(text.splitlines(), start=1):
            stripped = raw_line.split("//", 1)[0]
            if re.search(r"\.\s*MaxConcurrent(?:Workflows|Activities)\b", stripped):
                self.add(
                    "DWF-CS-002",
                    "WARNING",
                    f"{filepath}:{idx}",
                    "Obsolete `WorkflowRuntimeOptions.MaxConcurrentWorkflows` / `MaxConcurrentActivities` used",
                    "Marked `[Obsolete]` in `Dapr.Workflow` and ignored at runtime.",
                    "Configure `spec.workflow.maxConcurrentWorkflowInvocations` / `maxConcurrentActivityInvocations` in `kind: Configuration`.",
                )
            m_assign = re.search(
                r"\b(?:var|WorkflowState\??)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*await\b[^;]*\bGetWorkflowStateAsync\s*\(",
                stripped,
            )
            if m_assign:
                wf_state_vars.add(m_assign.group(1))
            for sv in wf_state_vars:
                if re.search(rf"\b{re.escape(sv)}\s*(?:is\s+(?:not\s+)?null|==\s*null|!=\s*null)\b", stripped) and ".Exists" not in stripped:
                    self.add(
                        "DWF-MGT-001",
                        "WARNING",
                        f"{filepath}:{idx}",
                        f"`{sv}` from `GetWorkflowStateAsync` checked against `null` instead of `!{sv}.Exists`",
                        "`DaprWorkflowClient.GetWorkflowStateAsync` catches `StatusCode.NotFound` and returns `new WorkflowState(null)` (a non-null wrapper where `.Exists` is `false`), so `state is null` is always `false`.",
                        f"Check `if (!{sv}.Exists)` instead of `if ({sv} is null)`.",
                    )

        for m_bin in re.finditer(r"\.\s*WithBinaryStorePayloads\s*\(", text):
            lineno = text[: m_bin.start()].count("\n") + 1
            depth = 0
            span_end = len(text)
            for idx in range(m_bin.end() - 1, len(text)):
                if text[idx] == "(":
                    depth += 1
                elif text[idx] == ")":
                    depth -= 1
                    if depth == 0:
                        span_end = idx + 1
                        break
            span_clean = "\n".join(ln.split("//", 1)[0] for ln in text[m_bin.start() : span_end].splitlines())
            if "PreferReference" not in span_clean and "PreferReference" not in text:
                self.add(
                    "DWF-CS-003",
                    "WARNING",
                    f"{filepath}:{lineno}",
                    "`.WithBinaryStorePayloads(...)` omits `PayloadWritePreference.PreferReference`",
                    "In `Dapr.Workflow` 1.19+, `BinaryStorePayloadOptions.WritePreference` defaults to `PayloadWritePreference.Preserve`, which performs zero automatic large-payload offloading unless `PreferReference` is configured.",
                    "Set `options.WritePreference = PayloadWritePreference.PreferReference` inside `.WithBinaryStorePayloads(options => { options.StoreName = \"blobstore\"; options.WritePreference = PayloadWritePreference.PreferReference; })`.",
                )

        # Scope determinism & constructor DI (`DAPR1305`) checks strictly to `Workflow<,>` class bodies
        for class_name, primary_ctor_args, base_line, body in _iter_csharp_workflow_classes(text):
            if primary_ctor_args and primary_ctor_args.strip():
                self.add(
                    "DWF-CS-001",
                    "CRITICAL",
                    f"{filepath}:{base_line}",
                    f".NET `Workflow` `{class_name}` declares primary constructor dependencies (`DAPR1305`)",
                    "`Dapr.Workflow` instantiates `Workflow<TIn, TOut>` with a parameterless constructor and forbids constructor DI in orchestrators.",
                    f"Remove constructor parameters from `{class_name}` and inject services into `WorkflowActivity<TIn, TOut>` classes instead.",
                )
            ctor_re = re.compile(rf"\b(?:public|internal|protected)\s+{re.escape(class_name)}\s*\(([^)]*)\)")
            for offset, line in enumerate(body.splitlines(), start=0):
                stripped = line.split("//", 1)[0]
                m_ctor = ctor_re.search(stripped)
                if m_ctor and m_ctor.group(1).strip():
                    self.add(
                        "DWF-CS-001",
                        "CRITICAL",
                        f"{filepath}:{base_line + offset}",
                        f".NET `Workflow` `{class_name}` declares parameterized constructor (`DAPR1305`)",
                        "`Dapr.Workflow` forbids constructor dependency injection on `Workflow<TIn, TOut>` orchestrators.",
                        f"Use a parameterless constructor on `{class_name}` and inject dependencies into `WorkflowActivity<TIn, TOut>` instead.",
                    )
                for bad, code, fix in (
                    (r"\bDateTime\.(?:Now|UtcNow)\b", "DWF-DET-001", "Use `context.CurrentUtcDateTime`."),
                    (r"\bGuid\.NewGuid\s*\(", "DWF-DET-001", "Use `context.NewGuid()` or generate inside a `WorkflowActivity`."),
                    (r"\b(?:Task\.Delay|Thread\.Sleep)\s*\(", "DWF-DET-002", "Use `await context.CreateTimer(...)`."),
                    (r"\bnew\s+HttpClient\s*\(", "DWF-DET-003", "Move HTTP calls into a `WorkflowActivity`."),
                ):
                    if re.search(bad, stripped):
                        self.add(
                            code,
                            "CRITICAL",
                            f"{filepath}:{base_line + offset}",
                            f"Non-deterministic call (`{bad}`) in .NET `Workflow` `{class_name}`",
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

        if "WorkflowContext" in text or "TWorkflow" in text or "registerWorkflow" in text or "callActivity" in text:
            for base_line, body in _iter_js_generator_bodies(text):
                for offset, line in enumerate(body.splitlines(), start=0):
                    stripped = line.split("//", 1)[0]
                    for bad, code, fix in (
                        (r"\bDate\.now\s*\(", "DWF-DET-001", "Use `ctx.getCurrentUtcDateTime()`."),
                        (r"\bMath\.random\s*\(", "DWF-DET-001", "Move randomness into an activity."),
                        (r"\brandomUUID\s*\(", "DWF-DET-001", "Generate UUIDs inside an activity."),
                        (r"\bfetch\s*\(", "DWF-DET-003", "Move `fetch()` into an activity (`yield ctx.callActivity(...)`)."),
                    ):
                        if re.search(bad, stripped):
                            self.add(
                                code,
                                "CRITICAL",
                                f"{filepath}:{base_line + offset}",
                                "Non-deterministic call in TS/JS workflow generator",
                                "Breaks workflow replay determinism.",
                                fix,
                            )

    def _check_go_or_java(self, filepath: Path, text: str, suffix: str) -> None:
        if suffix == ".go":
            if "WorkflowContext" not in text:
                return
            patterns = [
                (r"\btime\.Now\s*\(", "DWF-DET-001", "Use `ctx.CurrentUTCDateTime()`."),
                (r"\btime\.Sleep\s*\(", "DWF-DET-002", "Use `ctx.CreateTimer(...)`."),
                (r"\buuid\.New\s*\(", "DWF-DET-001", "Generate UUIDs inside an activity."),
            ]
            # Scope strictly to Go functions accepting `*workflow.WorkflowContext` (or `WorkflowContext`) so Activity functions in the same file pass cleanly
            fn_re = re.compile(r"\bfunc\b[^{]*\([^)]*\bWorkflowContext\b[^)]*\)[^{]*\{")
        else:
            if "implements Workflow" not in text and "WorkflowContext" not in text:
                return
            patterns = [
                (r"\b(?:Instant|LocalDateTime)\.now\s*\(", "DWF-DET-001", "Use `ctx.getCurrentInstant()`."),
                (r"\bUUID\.randomUUID\s*\(", "DWF-DET-001", "Generate UUIDs inside a `WorkflowActivity`."),
                (r"\bThread\.sleep\s*\(", "DWF-DET-002", "Use `ctx.createTimer(...)`."),
            ]
            # Scope strictly to Java classes implementing `Workflow` (not `WorkflowActivity`) or methods taking `WorkflowContext` (not `WorkflowActivityContext`)
            fn_re = re.compile(
                r"(?:\bclass\s+[A-Za-z0-9_]+\s+implements\s+(?:[A-Za-z0-9_.]+\.)?Workflow\b(?!Activity)[^{]*\{|\([ \t]*(?:final[ \t]+)?(?:[A-Za-z0-9_.]+\.)?WorkflowContext\b[ \t]+[A-Za-z0-9_]+[^)]*\)[^{]*\{)"
            )

        for m in fn_re.finditer(text):
            open_idx = m.end() - 1
            base_line = text[:open_idx].count("\n") + 1
            depth = 0
            end_idx = len(text)
            for idx in range(open_idx, len(text)):
                if text[idx] == "{":
                    depth += 1
                elif text[idx] == "}":
                    depth -= 1
                    if depth == 0:
                        end_idx = idx + 1
                        break
            body = text[open_idx:end_idx]
            for offset, line in enumerate(body.splitlines(), start=0):
                stripped = re.sub(r"(?<!:)//.*", "", line)
                for bad, code, fix in patterns:
                    if re.search(bad, stripped):
                        self.add(
                            code,
                            "CRITICAL",
                            f"{filepath}:{base_line + offset}",
                            "Non-deterministic call inside Dapr Workflow",
                            "Breaks workflow replay determinism.",
                            fix,
                        )


def _iter_csharp_workflow_classes(text: str) -> List[Tuple[str, str, int, str]]:
    """Extract `(class_name, primary_ctor_args, start_line, body)` for C# `Workflow<TIn, TOut>` classes."""
    results: List[Tuple[str, str, int, str]] = []
    pattern = re.compile(
        r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(([^)]*)\))?\s*:\s*(?:[A-Za-z0-9_.]+\.)?Workflow(?:Base)?\s*<[^{]+\{"
    )
    for m in pattern.finditer(text):
        class_name = m.group(1)
        primary_args = m.group(2) or ""
        open_idx = m.end() - 1
        start_line = text[: m.start()].count("\n") + 1
        body_start_line = text[:open_idx].count("\n") + 1
        depth = 0
        for idx in range(open_idx, len(text)):
            ch = text[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    results.append((class_name, primary_args, body_start_line if not primary_args else start_line, text[open_idx : idx + 1]))
                    break
    return results


def _iter_js_generator_bodies(text: str) -> List[Tuple[int, str]]:
    """Extract `(start_line, body)` for both `function*` and `async function*` blocks at any indentation."""
    results: List[Tuple[int, str]] = []
    for m in re.finditer(r"\b(?:async\s+)?function\s*\*[^{]*\{", text):
        open_idx = m.end() - 1
        start_line = text[:open_idx].count("\n") + 1
        depth = 0
        for idx in range(open_idx, len(text)):
            ch = text[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    results.append((start_line, text[open_idx : idx + 1]))
                    break
    return results


def _expr_name(expr: ast.expr) -> str:
    parts: List[str] = []
    cur = expr
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def _call_name(call: ast.Call) -> str:
    return _expr_name(call.func)


def _decorator_name(dec: ast.expr) -> str:
    target = dec.func if isinstance(dec, ast.Call) else dec
    return _expr_name(target)


def _annotation_tail(ann: Optional[ast.expr]) -> str:
    if ann is None:
        return ""
    if isinstance(ann, ast.Constant) and isinstance(ann.value, str):
        return ann.value.split(".")[-1].strip()
    name = _expr_name(ann)
    return name.split(".")[-1] if name else ""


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
            print(f"- [{f.code}] `{f.location}` - {f.message}")
            print(f"  Why: {f.why}")
            print(f"  Fix: {f.fix}")
        print()
    print(f"Status: {'PASSED' if passed else 'BLOCKED'}")


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # 1. Clean Python workflow + async dapr.aio.clients + 1.19 aio workflow client + DurableAgent
        (root / "good_app.py").write_text(
            """
from datetime import timedelta
from fastapi import FastAPI
from dapr.aio.clients import DaprClient
from dapr.ext.workflow import WorkflowRuntime, DaprWorkflowContext, when_all, when_any
from dapr.ext.workflow.aio import DaprWorkflowClient
from dapr_agents import DurableAgent, tool
import dapr.ext.workflow as wf

app = FastAPI()
wfr = WorkflowRuntime()
async_wf_client = DaprWorkflowClient()

@tool
def lookup_sku(sku: str) -> str:
    \"\"\"Look up inventory SKU status.\"\"\"
    return sku

@app.post("/job/{job_name}")
async def on_job(job_name: str):
    await async_wf_client.schedule_new_workflow(workflow="clean_wf", input=[job_name])
    async with DaprClient() as client:
        await client.save_state("statestore", job_name, "done")
    return {"ok": True}

@wfr.workflow(name="clean_wf")
def clean_wf(ctx: DaprWorkflowContext, items: list):
    now = ctx.current_utc_datetime
    rid = ctx.new_guid()
    yield ctx.create_timer(timedelta(seconds=5))
    evt = yield ctx.wait_for_external_event("approved", timeout=timedelta(minutes=30))
    race = yield when_any([ctx.wait_for_external_event("confirm"), ctx.create_timer(timedelta(minutes=5))])
    tasks = [ctx.call_activity("work", input=i) for i in items]
    res = yield when_all(tasks)
    return {"id": str(rid), "at": str(now), "evt": evt, "race": str(race), "res": res}

runtime = wf.WorkflowRuntime()
sub = DurableAgent(name="sub", role="Sub", goal="Help", instructions=["Be concise"], runtime=runtime)
sub.register(runtime)
lead = DurableAgent(name="lead", role="Lead", goal="Lead", instructions=["Delegate"], tools=[sub, lookup_sku], runtime=runtime)
""",
            encoding="utf-8",
        )
        v_good = DaprCodeValidator()
        assert v_good.validate_paths([root / "good_app.py"]), f"Expected good_app.py to pass, got {v_good.findings}"
        assert len(v_good.findings) == 0, f"Expected 0 findings on good_app.py, got {v_good.findings}"

        # 1b. Pinned Dapr 1.17.3 repo MUST pass cleanly
        (root / "requirements-117.txt").write_text(
            "dapr-ext-workflow==1.17.3\ndapr-ext-fastapi==1.17.3\ndurabletask-dapr==0.17.4\n",
            encoding="utf-8",
        )
        v_117 = DaprCodeValidator()
        assert v_117.validate_paths([root / "requirements-117.txt"])
        assert len(v_117.findings) == 0, f"Expected pinned 1.17 deps to pass cleanly, got {v_117.findings}"

        # 1c. Decorator-free generator workflow + cross-file `yield from` + hooks
        pkg = root / "subflows_pkg"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("", encoding="utf-8")
        (pkg / "steps.py").write_text(
            """
import random

def shared_subflow(ctx, doc_id: str):
    jitter = random.random()
    res = yield ctx.call_activity("score_doc", input={"id": doc_id, "j": jitter})
    return res
""",
            encoding="utf-8",
        )
        (pkg / "orchestrator.py").write_text(
            """
import os, uuid
from datetime import datetime
from dapr_agents.hooks import Hooks, RequireApproval
from subflows_pkg.steps import shared_subflow

def bad_policy(ctx):
    return uuid.uuid4()

def bad_llm_hook(ctx):
    return RequireApproval(reason="not allowed here")

hooks = Hooks(before_tool_call=[bad_policy], before_llm_call=[bad_llm_hook])

def undecorated_gen_wf(ctx, payload: dict):
    started = datetime.now()
    env_flag = os.environ["ENV"]
    approval = yield ctx.wait_for_external_event("human_gate")
    sub_res = yield from shared_subflow(ctx, payload["id"])
    while True:
        yield ctx.call_activity("poll_status", input=payload)
    return {"started": str(started), "env": env_flag, "approval": approval, "sub": sub_res}
""",
            encoding="utf-8",
        )
        v_subflows = DaprCodeValidator()
        assert not v_subflows.validate_paths([pkg])
        subflow_codes = [f.code for f in v_subflows.findings]
        assert subflow_codes.count("DWF-DET-001") == 3, f"Expected 3 DWF-DET-001 (incl. cross-file), got {v_subflows.findings}"
        for code in ("DAG-HOOK-001", "DAG-HOOK-002", "DWF-DET-006", "DWF-DET-007"):
            assert code in subflow_codes, f"Missing {code} in {v_subflows.findings}"

        # 2. Broken Python + requirements + C# workflow (scoped + DI + null check) + async TS generator
        (root / "requirements.txt").write_text("dapr-ext-workflow>=0.5.0\nflask-dapr\ndiagrid[catalyst]\n", encoding="utf-8")
        (root / "bad_app.py").write_text(
            """
import time, uuid
from datetime import datetime
from fastapi import FastAPI
from dapr.clients import DaprClient
from dapr.clients.aio import DaprClient as BadAsyncClient
from dapr.ext.fastapi import DaprApp
from dapr.ext.workflow import WorkflowRuntime, DaprWorkflowClient
from dapr_agents import AssistantAgent, DurableAgent, AgentPubSubConfig, OrchestrationMode, tool
from dapr_agents.workflow.utils.core import call_agent

app = FastAPI()
dapr_app = DaprApp(app)
wfr = WorkflowRuntime()
wf_client = DaprWorkflowClient()
OPENAI_API_KEY = "sk-1234567890abcdef"

@tool
def undocumented_tool(x: str) -> str:
    return x

@app.post("/api/job/{name}")
async def wrong_job(name: str):
    wf_client.schedule_new_workflow(workflow="broken_wf", input={})
    async with DaprClient() as c:
        await c.converse("llm", [])

@dapr_app.subscribe(pubsub="pubsub", topic="orders")
async def bad_sub(event: dict):
    try:
        raise RuntimeError("boom")
    except Exception:
        return {"status": "SUCCESS"}

def _helper_gen(ctx):
    for item in {"a", "b"}:
        yield ctx.call_activity("act", input=item)

@wfr.workflow(name="async_bad_wf")
async def async_bad_wf(ctx, x: dict):
    return x

@wfr.workflow(name="broken_wf")
def broken_wf(ctx, x: dict):
    t = datetime.now()
    u = uuid.uuid4()
    time.sleep(1)
    yield from _helper_gen(ctx)
    with DaprClient() as c:
        c.save_state("s", "k", "v")
    return (yield ctx.when_all([]))

bad_ps = AgentPubSubConfig(pubsub_name="pubsub", agent_topic="shared", broadcast_topic="shared")
bad_mode = OrchestrationMode.ROUND_ROBIN
unregistered = DurableAgent(name="u", role="R", instructions=["x"], approval=True)
parent = DurableAgent(name="p", role="P", instructions=["y"], tools=[unregistered])

@wfr.workflow(name="missing_appid_wf")
def missing_appid_wf(ctx, q: str):
    return (yield call_agent(ctx, "Researcher", input={"task": q}))
""",
            encoding="utf-8",
        )
        (root / "BadWorkflow.cs").write_text(
            """
using Dapr.Workflow;
public sealed class GoodActivity : WorkflowActivity<string, string> {
    public override Task<string> RunAsync(WorkflowActivityContext context, string input) {
        return Task.FromResult(DateTime.UtcNow.ToString()); // Valid inside Activity!
    }
}
public sealed class BadWorkflow(HttpClient http) : Workflow<string, string> {
    public override async Task<string> RunAsync(WorkflowContext context, string input) {
        var now = DateTime.UtcNow;
        await Task.Delay(1000);
        return now.ToString();
    }
}
public static class Endpoints {
    public static async Task Check(DaprWorkflowClient client, WorkflowRuntimeOptions opts) {
        opts.MaxConcurrentWorkflows = 10;
        builder.AddDaprWorkflow(o => o.RegisterWorkflow<BadWorkflow>()).WithBinaryStorePayloads("blobs");
        var state = await client.GetWorkflowStateAsync("id-1");
        if (state is null) return;
    }
}
""",
            encoding="utf-8",
        )
        (root / "bad_wf.ts").write_text(
            """
import { TWorkflow, WorkflowContext } from "@dapr/dapr";
export const orderWf: TWorkflow = async function* (ctx: WorkflowContext) {
  const started = Date.now();
  yield ctx.callActivity("charge", started);
};
""",
            encoding="utf-8",
        )

        v_bad = DaprCodeValidator()
        passed = v_bad.validate_paths(
            [root / "requirements.txt", root / "bad_app.py", root / "BadWorkflow.cs", root / "bad_wf.ts"]
        )
        codes = {f.code for f in v_bad.findings}
        assert not passed
        for expected in (
            "DPKG-001",
            "DPKG-002",
            "DPY-001",
            "DPY-002",
            "DPY-003",
            "DAG-001",
            "DAG-CFG-001",
            "DAG-WF-001",
            "DAG-ORCH-001",
            "DAG-ORCH-006",
            "DAG-TOOL-002",
            "DAG-SEC-001",
            "DK8S-006",
            "DPS-SUB-001",
            "DWF-DET-001",
            "DWF-DET-002",
            "DWF-DET-003",
            "DWF-DET-004",
            "DWF-DET-005",
            "DWF-DET-009",
            "DWF-ACT-004",
            "DWF-CS-001",
            "DWF-CS-002",
            "DWF-CS-003",
            "DWF-MGT-001",
        ):
            assert expected in codes, f"Missing expected code {expected} in {codes}"
        # Verify GoodActivity's DateTime.UtcNow was NOT flagged!
        cs_det_lines = [f.location for f in v_bad.findings if f.location.startswith(str(root / "BadWorkflow.cs")) and f.code == "DWF-DET-001"]
        assert len(cs_det_lines) == 1, f"Expected only BadWorkflow DateTime.UtcNow to be flagged, got {cs_det_lines}"

    print("PASS  validate_dapr_code.py self-test (cross-file workflows, decorator-free generators, dapr-agents, .NET & SDK checks succeeded)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Dapr & Dapr Agents application code and dependencies.")
    parser.add_argument("paths", nargs="*", help="Files or directories to scan")
    parser.add_argument("--exclude", action="append", default=[], help="Directory name or glob pattern to exclude (repeatable)")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.print_help()
        return 1

    validator = DaprCodeValidator(excludes=args.exclude)
    passed = validator.validate_paths([Path(p) for p in args.paths])
    print_report(passed, validator.findings, args.paths, as_json=args.json)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
