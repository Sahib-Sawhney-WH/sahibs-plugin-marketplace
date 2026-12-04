#!/usr/bin/env python3
"""
MCP Forge Static Security, Protocol, SDK v2 & Token-Budget Validator (v1.1.0)
Zero-dependency analyzer for Python, TypeScript/JS, C#, Go MCP servers and `.mcp.json` / `server.json`.

Enforces:
  - MCP-PROTO-001: `print(...)` / `sys.stdout.write` / `console.log` / `Console.WriteLine` / `fmt.Println` inside `stdio` MCP server
  - MCP-PROTO-002: Deprecated `2024-11-05` `SseServerTransport` or split `/sse` + `/messages` routes
  - MCP-SEC-001:   HTTP MCP server bound to `0.0.0.0` without OAuth / JWT verification, or wildcard CORS (`*`) with credentials
  - MCP-SEC-002:   Confused-deputy forwarding of incoming client `Authorization` token (inline or variable-mediated) to upstream API
  - MCP-SEC-003:   Command/code injection (`shell=True`, `os.system`, `os.popen`, `eval`, `exec`, `create_subprocess_shell`, TS `child_process.exec`/`execSync`, `new Function`) or unguarded path traversal
  - MCP-SDK-001:   Retired Python `mcp` SDK v1 `mcp.server.fastmcp` import (`ModuleNotFoundError` in `mcp>=2.0`)
  - MCP-TOOL-001:  `@mcp.tool` missing description/docstring or `annotations` (`readOnlyHint`/`destructiveHint`)
  - MCP-TOOL-002:  Blocking `requests.*` or `time.sleep(...)` inside `async def` MCP tool
  - MCP-CTX-001:   Oversized tool docstring/description (`> 1200` chars) bloating LLM context window
  - MCP-CFG-001:   Hardcoded plaintext secret/token inside `.mcp.json`, `.vscode/mcp.json`, `claude_desktop_config.json`, or `server.json`
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Set, Tuple

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", "bin", "obj"}
TARGET_EXTS = {".py", ".ts", ".js", ".cs", ".go", ".json"}
SENSITIVE_ENV_SUBSTRINGS = ("secret", "password", "passwd", "credential", "api_key", "apikey", "private_key", "authorization")
NON_SECRET_ENV_NAMES = {"max_tokens", "token_limit", "max_output_tokens", "timeout_key", "cache_key", "sort_key", "partition_key"}
ENV_PLACEHOLDER_ANYWHERE_RE = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_.:-]*\}|^<[A-Za-z0-9_-]+>$")
SAFE_TOKEN_EXCHANGE_TOKENS = ("obo", "on_behalf_of", "onbehalfof", "exchange", "verify", "decode", "introspect")


def _is_sensitive_config_key(key: str) -> bool:
    low = key.strip().lower()
    if low in NON_SECRET_ENV_NAMES or low.endswith(("_max_tokens", "_token_limit", "_count")):
        return False
    if any(sub in low for sub in SENSITIVE_ENV_SUBSTRINGS):
        return True
    parts = [p for p in re.split(r"[^a-z0-9]+", low) if p]
    return "token" in parts or (parts and parts[-1] == "key" and low not in {"primary_key", "foreign_key", "routing_key"})


@dataclass
class McpFinding:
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


def _resolved_call_name(call: ast.Call, aliases: Dict[str, str]) -> str:
    raw = _expr_name(call.func)
    if not raw:
        return ""
    if "." in raw:
        head, rest = raw.split(".", 1)
        if head in aliases:
            return f"{aliases[head]}.{rest}"
        return raw
    return aliases.get(raw, raw)


def _strip_c_comments_preserve_lines(text: str) -> List[str]:
    no_block = re.sub(
        r"/\*[\s\S]*?\*/",
        lambda m: "\n" * m.group(0).count("\n"),
        text,
    )
    return [re.sub(r"(?<!:)//.*", "", ln) for ln in no_block.splitlines()]


def _calls_safe_token_helper(expr: ast.expr) -> bool:
    for sub in ast.walk(expr):
        if isinstance(sub, ast.Call):
            cname = _expr_name(sub.func).lower()
            if any(tok in cname for tok in SAFE_TOKEN_EXCHANGE_TOKENS):
                return True
    return False


def _is_py_incoming_auth_expr(expr: ast.expr) -> bool:
    if _calls_safe_token_helper(expr):
        return False
    for sub in ast.walk(expr):
        if isinstance(sub, ast.Subscript):
            base_src = (ast.unparse(sub.value) if hasattr(ast, "unparse") else "").lower()
            if "headers" in base_src:
                sl = sub.slice
                if isinstance(sl, ast.Constant) and isinstance(sl.value, str) and sl.value.lower() == "authorization":
                    return True
        elif isinstance(sub, ast.Call):
            if isinstance(sub.func, ast.Attribute) and sub.func.attr.lower() == "get" and sub.args:
                base_src = (ast.unparse(sub.func.value) if hasattr(ast, "unparse") else "").lower()
                first_arg = sub.args[0]
                if (
                    "headers" in base_src
                    and isinstance(first_arg, ast.Constant)
                    and isinstance(first_arg.value, str)
                    and first_arg.value.lower() == "authorization"
                ):
                    return True
            cname = _expr_name(sub.func).lower()
            if cname.endswith("get_access_token"):
                return True
    return False


class McpServerValidator:
    def __init__(self) -> None:
        self.findings: List[McpFinding] = []
        self._sec002_locations: Set[Tuple[str, int]] = set()

    def add(self, code: str, severity: str, location: str, message: str, why: str, fix: str) -> None:
        self.findings.append(McpFinding(code, severity, location, message, why, fix))

    def validate_paths(self, paths: Iterable[Path]) -> bool:
        files: List[Path] = []
        for p in paths:
            if p.is_file():
                files.append(p)
            elif p.is_dir():
                for item in sorted(p.rglob("*")):
                    if item.is_file() and not any(part in SKIP_DIRS for part in item.parts):
                        if item.suffix.lower() in TARGET_EXTS and item.name not in {"validate_mcp_server.py", "probe_mcp_server.py"}:
                            files.append(item)
            else:
                self.add("PARSE-000", "CRITICAL", str(p), "Path does not exist", "Target missing.", "Pass a valid path.")

        for f in files:
            if f.name in {"validate_mcp_server.py", "probe_mcp_server.py"}:
                continue
            self._validate_file(f)
        return not any(x.severity == "CRITICAL" for x in self.findings)

    def _validate_file(self, filepath: Path) -> None:
        try:
            text = filepath.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            return

        low_name = filepath.name.lower()
        ext = filepath.suffix.lower()

        if ext == ".json":
            if (
                low_name in {".mcp.json", "mcp.json", "claude_desktop_config.json", "server.json"}
                or '"mcpServers"' in text
                or ('"servers"' in text and ".vscode" in {p.lower() for p in filepath.parts})
            ):
                self._check_mcp_json(filepath, text)
            return

        looks_like_mcp = any(
            tok in text
            for tok in (
                "FastMCP",
                "fastmcp",
                "MCPServer",
                "mcp.server",
                "@modelcontextprotocol/",
                "McpServer",
                "McpServerTool",
                "NewMCPServer",
                "mcp.NewServer",
                "StdioServerTransport",
                "StreamableHTTPServerTransport",
                "WithStdioServerTransport",
                "ServeStdio",
                "ModelContextProtocol",
            )
        )
        if not looks_like_mcp:
            return

        if ext == ".py":
            self._check_python_mcp(filepath, text)
        elif ext in {".ts", ".js"}:
            self._check_ts_mcp(filepath, text)
        elif ext == ".cs":
            self._check_cs_mcp(filepath, text)
        elif ext == ".go":
            self._check_go_mcp(filepath, text)

        self._check_shared_mcp_patterns(filepath, text)

    def _check_mcp_json(self, filepath: Path, text: str) -> None:
        try:
            data = json.loads(text)
        except Exception as exc:  # noqa: BLE001
            self.add("PARSE-001", "CRITICAL", str(filepath), f"Invalid JSON in `{filepath.name}`: {exc}", "Host cannot load MCP config.", "Fix JSON syntax.")
            return

        if not isinstance(data, dict):
            return

        # 1. `.mcp.json` (`mcpServers`) and `.vscode/mcp.json` (`servers`)
        servers = data.get("mcpServers") or data.get("servers")
        if isinstance(servers, dict):
            for sname, sdef in servers.items():
                if not isinstance(sdef, dict):
                    continue
                for map_field in ("env", "headers"):
                    kv_map = sdef.get(map_field)
                    if isinstance(kv_map, dict):
                        for ek, ev in kv_map.items():
                            if _is_sensitive_config_key(str(ek)) and isinstance(ev, str):
                                val = ev.strip()
                                if val and not ENV_PLACEHOLDER_ANYWHERE_RE.search(val):
                                    self.add(
                                        "MCP-CFG-001",
                                        "CRITICAL",
                                        f"{filepath}:{sname}.{map_field}.{ek}",
                                        f"Hardcoded secret literal in MCP config `{map_field}.{ek}`",
                                        "Committing plaintext credentials in MCP config files leaks keys to version control.",
                                        f"Replace literal value with `${{{str(ek).upper().replace('-', '_')}}}`.",
                                    )

        # 2. Official MCP Registry `server.json` (`packages[].environmentVariables`)
        for idx, pkg in enumerate(data.get("packages") or []):
            if not isinstance(pkg, dict):
                continue
            for evar in pkg.get("environmentVariables") or []:
                if isinstance(evar, dict):
                    ename = str(evar.get("name", ""))
                    default_val = str(evar.get("default") or evar.get("value") or "").strip()
                    if default_val and (evar.get("isSecret") is True or _is_sensitive_config_key(ename)):
                        if not ENV_PLACEHOLDER_ANYWHERE_RE.search(default_val):
                            self.add(
                                "MCP-CFG-001",
                                "CRITICAL",
                                f"{filepath}:packages[{idx}].environmentVariables.{ename}",
                                f"Plaintext secret value committed in `server.json` environment variable `{ename}`",
                                "Published MCP Registry `server.json` manifests are public metadata.",
                                "Omit `default`/`value` on secret variables and set `\"isSecret\": true`.",
                            )

    def _check_python_mcp(self, filepath: Path, text: str) -> None:
        try:
            tree = ast.parse(text, filename=str(filepath))
        except SyntaxError as exc:
            self.add("PARSE-001", "CRITICAL", f"{filepath}:{exc.lineno or 1}", f"Python syntax error: {exc.msg}", "Cannot parse file.", "Fix syntax.")
            return

        import_aliases: Dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                mod = node.module
                if mod == "mcp.server.fastmcp" or mod.startswith("mcp.server.fastmcp."):
                    self.add(
                        "MCP-SDK-001",
                        "WARNING",
                        f"{filepath}:{node.lineno}",
                        f"Retired `mcp` SDK v1 import `from {mod} import ...` (`ModuleNotFoundError` in `mcp>=2.0`)",
                        "Python `mcp` SDK v2 removed `mcp.server.fastmcp` (`FastMCP` and `ToolError` moved to `MCPServer` / `MCPServerError`).",
                        "Use `from mcp.server import MCPServer` (`MCPServerError`, `ctx.mcp_server`) in official `mcp` SDK v2, or `from fastmcp import FastMCP` (`pip install fastmcp`).",
                    )
                for alias in node.names:
                    local_name = alias.asname or alias.name
                    import_aliases[local_name] = f"{mod}.{alias.name}"
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "mcp.server.fastmcp" or alias.name.startswith("mcp.server.fastmcp."):
                        self.add(
                            "MCP-SDK-001",
                            "WARNING",
                            f"{filepath}:{node.lineno}",
                            f"Retired `mcp` SDK v1 import `import {alias.name}` (`ModuleNotFoundError` in `mcp>=2.0`)",
                            "Python `mcp` SDK v2 removed `mcp.server.fastmcp`.",
                            "Use `from mcp.server import MCPServer` in official `mcp` SDK v2, or `from fastmcp import FastMCP` (`pip install fastmcp`).",
                        )
                    local_name = alias.asname or alias.name
                    import_aliases[local_name] = alias.name

        pure_http_only = ("streamable-http" in text or "streamable_http_app" in text) and not any(
            tok in text for tok in ('"stdio"', "'stdio'", "stdio_server", "MCP_TRANSPORT", ".run()")
        )
        has_safe_helper = any(
            isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(tok in n.name.lower() for tok in ("safe_resolve", "resolve_safe"))
            for n in ast.walk(tree)
        )

        # File-wide Python command & code injection checks (`MCP-SEC-003`)
        seen_cmd_injection_lines: Set[int] = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            resolved = _resolved_call_name(node, import_aliases)
            if resolved in {
                "os.system",
                "os.popen",
                "asyncio.create_subprocess_shell",
                "eval",
                "builtins.eval",
                "exec",
                "builtins.exec",
            }:
                if node.lineno not in seen_cmd_injection_lines:
                    seen_cmd_injection_lines.add(node.lineno)
                    self.add(
                        "MCP-SEC-003",
                        "CRITICAL",
                        f"{filepath}:{node.lineno}",
                        f"Dangerous `{resolved}(...)` command/code execution call in Python MCP server",
                        "LLM-controlled arguments reaching a shell or `eval`/`exec` enable arbitrary remote code execution.",
                        "Use `subprocess.run([...], shell=False)` or `asyncio.create_subprocess_exec(...)` with validated argument lists, and remove `eval`/`exec`.",
                    )
            elif resolved.startswith("subprocess.") and any(
                kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                for kw in node.keywords
            ):
                if node.lineno not in seen_cmd_injection_lines:
                    seen_cmd_injection_lines.add(node.lineno)
                    self.add(
                        "MCP-SEC-003",
                        "CRITICAL",
                        f"{filepath}:{node.lineno}",
                        f"`{resolved}(..., shell=True)` inside Python MCP server",
                        "LLM-controlled tool arguments passed to a shell enable arbitrary command execution.",
                        "Pass a fixed argument list with `shell=False` and validate allowed arguments.",
                    )

        # Confused-deputy variable-mediated & inline token passthrough (`MCP-SEC-002`)
        scopes: List[ast.AST] = [tree] + [
            n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        for scope in scopes:
            self._check_python_token_passthrough(filepath, scope)

        tool_call_ids: Set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                is_tool = any(
                    (_expr_name(d.func if isinstance(d, ast.Call) else d).endswith(".tool") or _expr_name(d.func if isinstance(d, ast.Call) else d) == "tool")
                    for d in node.decorator_list
                )
                if is_tool:
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.Call):
                            tool_call_ids.add(id(sub))
                    self._check_python_tool_fn(
                        filepath,
                        node,
                        pure_http_only=pure_http_only,
                        has_safe_helper=has_safe_helper,
                    )

        if not pure_http_only:
            cli_test_call_ids: Set[int] = set()
            for fn in ast.walk(tree):
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                    "self_test" in fn.name.lower() or fn.name.startswith("test_")
                ):
                    for sub in ast.walk(fn):
                        if isinstance(sub, ast.Call):
                            cli_test_call_ids.add(id(sub))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and id(node) not in tool_call_ids and id(node) not in cli_test_call_ids:
                    cname = _expr_name(node.func)
                    if cname in {"print", "sys.stdout.write"}:
                        has_stderr_file = any(
                            kw.arg == "file" and "stderr" in (ast.unparse(kw.value) if hasattr(ast, "unparse") else "")
                            for kw in node.keywords
                        )
                        if not has_stderr_file:
                            self.add(
                                "MCP-PROTO-001",
                                "CRITICAL",
                                f"{filepath}:{node.lineno}",
                                f"`{cname}(...)` writes to `stdout` inside a `stdio` MCP server",
                                "Any non-JSON text written to `stdout` corrupts the MCP JSON-RPC 2.0 frame stream and crashes client connections.",
                                "Write all logs to `sys.stderr` (`logging.basicConfig(stream=sys.stderr)` or `print(..., file=sys.stderr)`).",
                            )

    def _check_python_token_passthrough(self, filepath: Path, scope: ast.AST) -> None:
        direct_nodes = list(ast.iter_child_nodes(scope))
        stmts: List[ast.AST] = []
        for child in direct_nodes:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            stmts.append(child)
            for sub in ast.walk(child):
                if not isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    stmts.append(sub)

        assigns: List[Tuple[str, ast.expr]] = []
        for node in stmts:
            if isinstance(node, ast.Assign) and node.value is not None:
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        assigns.append((tgt.id, node.value))
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
                assigns.append((node.target.id, node.value))

        tainted_vars: Set[str] = set()
        tainted_header_dicts: Set[str] = set()
        for _ in range(2):
            for var_name, rhs in assigns:
                if _calls_safe_token_helper(rhs):
                    continue
                if isinstance(rhs, ast.Dict):
                    for k, v in zip(rhs.keys, rhs.values):
                        if (
                            isinstance(k, ast.Constant)
                            and isinstance(k.value, str)
                            and k.value.lower() in {"authorization", "proxy-authorization"}
                            and v is not None
                        ):
                            if _is_py_incoming_auth_expr(v) or any(
                                isinstance(n, ast.Name) and n.id in tainted_vars for n in ast.walk(v)
                            ):
                                tainted_header_dicts.add(var_name)
                    continue
                if _is_py_incoming_auth_expr(rhs) or any(
                    isinstance(n, ast.Name) and n.id in tainted_vars for n in ast.walk(rhs)
                ):
                    tainted_vars.add(var_name)

        for node in stmts:
            if not isinstance(node, ast.Call):
                continue
            for kw in node.keywords:
                if kw.arg != "headers":
                    continue
                flagged = False
                if isinstance(kw.value, ast.Dict):
                    for k, v in zip(kw.value.keys, kw.value.values):
                        if (
                            isinstance(k, ast.Constant)
                            and isinstance(k.value, str)
                            and k.value.lower() in {"authorization", "proxy-authorization"}
                            and v is not None
                        ):
                            if _is_py_incoming_auth_expr(v) or any(
                                isinstance(n, ast.Name) and n.id in tainted_vars for n in ast.walk(v)
                            ):
                                flagged = True
                                break
                elif isinstance(kw.value, ast.Name) and kw.value.id in tainted_header_dicts:
                    flagged = True

                loc_key = (str(filepath), node.lineno)
                if flagged and loc_key not in self._sec002_locations:
                    self._sec002_locations.add(loc_key)
                    self.add(
                        "MCP-SEC-002",
                        "CRITICAL",
                        f"{filepath}:{node.lineno}",
                        "Incoming MCP client `Authorization` token forwarded to an upstream HTTP request",
                        "Creates a confused-deputy vulnerability explicitly prohibited by the MCP Authorization specification.",
                        "Validate the token's `aud` (`RFC 8707`) for this MCP server and acquire upstream tokens separately via OBO (`RFC 8693`) or Workload Identity.",
                    )

    def _check_python_tool_fn(
        self,
        filepath: Path,
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        *,
        pure_http_only: bool,
        has_safe_helper: bool,
    ) -> None:
        tool_dec: ast.expr | None = None
        for dec in fn.decorator_list:
            target = dec.func if isinstance(dec, ast.Call) else dec
            dname = _expr_name(target)
            if dname.endswith(".tool") or dname == "tool":
                tool_dec = dec
                break
        if tool_dec is None:
            return

        doc = ast.get_docstring(fn) or ""
        explicit_desc = ""
        if isinstance(tool_dec, ast.Call):
            for kw in tool_dec.keywords:
                if kw.arg == "description" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    explicit_desc = kw.value.value
        effective_desc = (doc or explicit_desc).strip()
        has_annotations = isinstance(tool_dec, ast.Call) and any(kw.arg == "annotations" for kw in tool_dec.keywords)
        if not effective_desc or not has_annotations:
            missing_parts = []
            if not effective_desc:
                missing_parts.append("docstring/description")
            if not has_annotations:
                missing_parts.append("annotations=ToolAnnotations(...)")
            self.add(
                "MCP-TOOL-001",
                "WARNING",
                f"{filepath}:{fn.lineno}",
                f"MCP tool `{fn.name}` omits {' and '.join(missing_parts)}",
                "Missing descriptions hurt tool selection, and missing `readOnlyHint`/`destructiveHint` prevents safe host approval gating.",
                f"Add a concise docstring and `annotations=ToolAnnotations(readOnlyHint=..., destructiveHint=...)` on `{fn.name}`.",
            )
        elif len(effective_desc) > 1200:
            self.add(
                "MCP-CTX-001",
                "WARNING",
                f"{filepath}:{fn.lineno}",
                f"MCP tool `{fn.name}` description is `{len(effective_desc)}` chars (>1,200 chars)",
                "Oversized tool descriptions are re-sent in `tools/list` on every model turn, wasting context budget.",
                "Keep tool descriptions <= 350 tokens and move detailed playbooks to `skill://` or `docs://` MCP resources.",
            )

        param_names: Set[str] = {a.arg for a in (list(fn.args.args) + list(fn.args.kwonlyargs))}
        fn_src = ast.unparse(fn) if hasattr(ast, "unparse") else ""
        has_path_guard = ("is_relative_to" in fn_src) or has_safe_helper

        for sub in ast.walk(fn):
            if not isinstance(sub, ast.Call):
                continue
            cname = _expr_name(sub.func)

            if not pure_http_only and cname in {"print", "sys.stdout.write"}:
                has_stderr = any(
                    kw.arg == "file" and "stderr" in (ast.unparse(kw.value) if hasattr(ast, "unparse") else "")
                    for kw in sub.keywords
                )
                if not has_stderr:
                    self.add(
                        "MCP-PROTO-001",
                        "CRITICAL",
                        f"{filepath}:{sub.lineno}",
                        f"`{cname}(...)` writes to `stdout` inside MCP tool `{fn.name}`",
                        "Any non-JSON text written to `stdout` corrupts JSON-RPC 2.0 frames when the server runs over `stdio`.",
                        "Write logs to `sys.stderr` (`logger.info(...)` configured with `stream=sys.stderr`).",
                    )

            if isinstance(fn, ast.AsyncFunctionDef) and (
                cname.startswith("requests.") or cname in {"time.sleep", "urllib.request.urlopen"}
            ):
                self.add(
                    "MCP-TOOL-002",
                    "CRITICAL",
                    f"{filepath}:{sub.lineno}",
                    f"Blocking `{cname}(...)` inside `async def` tool `{fn.name}`",
                    "Blocks the Python asyncio event loop and stalls all concurrent MCP requests.",
                    "Use `httpx.AsyncClient` / `asyncio.sleep` or offload CPU/sync work with `await asyncio.to_thread(...)`.",
                )

            if not has_path_guard:
                if cname in {"open", "os.remove", "os.unlink", "shutil.rmtree"} and sub.args:
                    if any(isinstance(n, ast.Name) and n.id in param_names for n in ast.walk(sub.args[0])):
                        self.add(
                            "MCP-SEC-003",
                            "CRITICAL",
                            f"{filepath}:{sub.lineno}",
                            f"Unguarded `{cname}(...)` on tool parameter in `{fn.name}` without `is_relative_to` containment",
                            "Allows `../../etc/passwd` or `.env` path traversal from prompt injection.",
                            "Canonicalize paths and assert `candidate.resolve().is_relative_to(WORKSPACE_ROOT)` before file access.",
                        )
                elif isinstance(sub.func, ast.Attribute) and sub.func.attr in {"read_text", "write_text", "read_bytes", "write_bytes"}:
                    if any(isinstance(n, ast.Name) and n.id in param_names for n in ast.walk(sub.func.value)):
                        self.add(
                            "MCP-SEC-003",
                            "CRITICAL",
                            f"{filepath}:{sub.lineno}",
                            f"Unguarded `Path.{sub.func.attr}(...)` on tool parameter in `{fn.name}` without `is_relative_to` containment",
                            "Allows arbitrary filesystem read/write via `../` traversal.",
                            "Canonicalize paths and assert `candidate.resolve().is_relative_to(WORKSPACE_ROOT)` before reading or writing.",
                        )

    def _check_ts_mcp(self, filepath: Path, text: str) -> None:
        clean_lines = _strip_c_comments_preserve_lines(text)
        clean_code = "\n".join(clean_lines)
        uses_stdio = "StdioServerTransport" in clean_code

        has_child_process = bool(re.search(r"""['"](?:node:)?child_process['"]""", clean_code))
        cp_aliases: Set[str] = {"child_process"}
        for m in re.finditer(
            r"""import\s+(?:\*\s+as\s+)?([A-Za-z_$][\w$]*)\s+from\s+['"](?:node:)?child_process['"]""",
            clean_code,
        ):
            cp_aliases.add(m.group(1))
        for m in re.finditer(
            r"""(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*require\(\s*['"](?:node:)?child_process['"]\s*\)""",
            clean_code,
        ):
            cp_aliases.add(m.group(1))

        has_named_exec = bool(
            re.search(
                r"""(?:import\s*\{[^}]*\bexec\b[^}]*\}\s*from\s*['"](?:node:)?child_process['"]|require\(\s*['"](?:node:)?child_process['"]\s*\))""",
                clean_code,
            )
            and re.search(r"""\{\s*[^}]*\bexec\b[^}]*\}""", clean_code)
        )

        for idx, line in enumerate(clean_lines, start=1):
            if uses_stdio and re.search(r"\bconsole\.(?:log|info|debug)\s*\(", line):
                self.add(
                    "MCP-PROTO-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "`console.log(...)` writes to `stdout` in TypeScript/JS `StdioServerTransport` server",
                    "Corrupts JSON-RPC frames over `stdio`.",
                    "Replace `console.log(...)` with `console.error(...)`.",
                )

            cp_ns_match = any(
                re.search(rf"\b{re.escape(alias)}\.(?:exec|execSync)\s*\(", line)
                for alias in cp_aliases
            )
            named_exec_match = has_named_exec and bool(
                re.search(r"(?<![.\w$])exec\s*\(|promisify\s*\(\s*exec\s*\)", line)
            )
            exec_sync_match = has_child_process and bool(re.search(r"(?<![.\w$])execSync\s*\(", line))
            eval_or_fn_match = bool(
                re.search(r"(?:(?<![.\w$])eval|\b(?:globalThis|window)\.eval)\s*\(|\bnew\s+Function\s*\(", line)
            )
            if cp_ns_match or named_exec_match or exec_sync_match or eval_or_fn_match:
                self.add(
                    "MCP-SEC-003",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "Dangerous shell/code execution (`child_process.exec`/`execSync`, `eval`, or `new Function`) in TS/JS MCP server",
                    "Enables arbitrary command or code injection when handling untrusted tool inputs.",
                    "Use `execFile` / `spawn` with argument arrays (`shell: false`), and remove `eval()` / `new Function()`.",
                )

        # Variable-mediated & inline confused-deputy token forwarding in TS/JS (`MCP-SEC-002`)
        tainted_vars: Set[str] = set()
        for m in re.finditer(
            r"""(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*([^\n;]+)""",
            clean_code,
        ):
            var_name, rhs = m.group(1), m.group(2)
            if any(tok in rhs.lower() for tok in SAFE_TOKEN_EXCHANGE_TOKENS):
                continue
            if re.search(
                r"""(?:req|request|ctx\.req|c\.req)[\w.?]*headers(?:\??\.authorization\b|\??\[\s*['"]authorization['"]\s*\]|\??\.get\(\s*['"]authorization['"]\s*\))""",
                rhs,
                re.I,
            ):
                tainted_vars.add(var_name)

        for m in re.finditer(
            r"""(?:const|let|var)\s*\{\s*authorization(?:\s*:\s*([A-Za-z_$][\w$]*))?\s*\}\s*=\s*(?:req|request|ctx\.req)\.headers""",
            clean_code,
            re.I,
        ):
            tainted_vars.add(m.group(1) or "authorization")

        # 1-hop taint propagation (e.g. `const bearer = `Bearer ${auth}``)
        if tainted_vars:
            for m in re.finditer(
                r"""(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*([^\n;]+)""",
                clean_code,
            ):
                var_name, rhs = m.group(1), m.group(2)
                if any(tok in rhs.lower() for tok in SAFE_TOKEN_EXCHANGE_TOKENS):
                    continue
                if any(re.search(rf"\b{re.escape(tv)}\b", rhs) for tv in list(tainted_vars)):
                    tainted_vars.add(var_name)

        ts_sink_patterns = [
            re.compile(
                r"""["']?Authorization["']?\s*:\s*(?:`[^`]*\$\{\s*)?(?:req|request|ctx\.req)[\w.?]*headers(?:\??\.authorization\b|\??\[\s*['"]authorization['"]\s*\]|\??\.get\(\s*['"]authorization['"]\s*\))""",
                re.I,
            )
        ]
        for tv in tainted_vars:
            esc = re.escape(tv)
            ts_sink_patterns.append(
                re.compile(
                    rf"""["']?Authorization["']?\s*:\s*(?:`[^`]*\$\{{\s*{esc}\b[^}}]*\}}|{esc}\b)""",
                    re.I,
                )
            )
            if tv == "authorization":
                ts_sink_patterns.append(re.compile(r"""headers\s*:\s*\{[^}]*\bauthorization\b\s*[,}]"""))

        for pat in ts_sink_patterns:
            for m in pat.finditer(clean_code):
                lineno = clean_code[: m.start()].count("\n") + 1
                loc_key = (str(filepath), lineno)
                if loc_key not in self._sec002_locations:
                    self._sec002_locations.add(loc_key)
                    self.add(
                        "MCP-SEC-002",
                        "CRITICAL",
                        f"{filepath}:{lineno}",
                        "Incoming MCP client `Authorization` token forwarded to an upstream HTTP call",
                        "Creates a confused-deputy vulnerability explicitly prohibited by the MCP Authorization specification.",
                        "Validate the token's `aud` (`RFC 8707`) for this MCP server and acquire upstream tokens separately via OBO (`RFC 8693`) or Workload Identity.",
                    )

    def _check_cs_mcp(self, filepath: Path, text: str) -> None:
        uses_stdio = "WithStdioServerTransport" in text
        for idx, line in enumerate(_strip_c_comments_preserve_lines(text), start=1):
            if uses_stdio and "Console.WriteLine(" in line:
                self.add(
                    "MCP-PROTO-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "`Console.WriteLine(...)` writes to `stdout` in C# `WithStdioServerTransport` server",
                    "Corrupts JSON-RPC frames over `stdio`.",
                    "Log via `ILogger` configured to write to `Console.Error` (`LogToStandardErrorThreshold`).",
                )

    def _check_go_mcp(self, filepath: Path, text: str) -> None:
        uses_stdio = "ServeStdio" in text or "StdioTransport" in text
        for idx, line in enumerate(_strip_c_comments_preserve_lines(text), start=1):
            if uses_stdio and ("fmt.Println(" in line or "fmt.Printf(" in line):
                self.add(
                    "MCP-PROTO-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "`fmt.Print*` writes to `stdout` in Go `stdio` MCP server",
                    "Corrupts JSON-RPC frames over `stdio`.",
                    "Write logs to `os.Stderr` (`slog.NewJSONHandler(os.Stderr, nil)`).",
                )

    def _check_shared_mcp_patterns(self, filepath: Path, text: str) -> None:
        no_c_comments = "\n".join(_strip_c_comments_preserve_lines(text))
        code_lines = [ln.split("#", 1)[0] for ln in no_c_comments.splitlines()]
        code_only = "\n".join(code_lines)

        if "SseServerTransport" in code_only or ('"/sse"' in code_only and '"/messages"' in code_only):
            self.add(
                "MCP-PROTO-002",
                "WARNING",
                f"{filepath}:1",
                "Deprecated `2024-11-05` SSE transport (`SseServerTransport` / split `/sse` + `/messages`) detected",
                "Legacy split SSE endpoints require sticky connections and were superseded by Streamable HTTP (`2025-11-25` & stateless `2026-07-28`).",
                "Migrate to single-endpoint Streamable HTTP (`/mcp`, `StreamableHTTPServerTransport` / `transport=\"streamable-http\"`).",
            )

        binds_all = ('"0.0.0.0"' in code_only) or ("'0.0.0.0'" in code_only)
        has_auth = any(
            tok in code_only.lower()
            for tok in ("oauth", "jwt", "jwks", "verify_token", "tokenverifier", "authmiddleware", "bearer", "requireauthorization")
        )
        if binds_all and not has_auth:
            self.add(
                "MCP-SEC-001",
                "CRITICAL",
                f"{filepath}:1",
                "HTTP MCP server binds `0.0.0.0` without OAuth 2.1 / JWT bearer verification",
                "Exposes MCP tools to unauthenticated network callers (`Origin` checks alone do not stop non-browser clients on `0.0.0.0`).",
                "Bind local servers to `127.0.0.1` + validate `Origin`/`Host`, or enforce OAuth 2.1 (`RFC 9728` / `RFC 8707` audience validation).",
            )

        cors_wildcard_creds = (
            re.search(
                r"""cors\s*\(\s*\{[^}]*(?:origin\s*:\s*["']\*["'][^}]*credentials\s*:\s*true|credentials\s*:\s*true[^}]*origin\s*:\s*["']\*["'])""",
                code_only,
                re.I | re.S,
            )
            or re.search(
                r"""CORSMiddleware\s*\([\s\S]{0,400}?(?:allow_origins\s*=\s*\[\s*["']\*["']\s*\][\s\S]{0,400}?allow_credentials\s*=\s*True|allow_credentials\s*=\s*True[\s\S]{0,400}?allow_origins\s*=\s*\[\s*["']\*["']\s*\])""",
                code_only,
            )
            or (
                re.search(r"""Access-Control-Allow-Origin["']?\s*[:,]\s*["']\*["']""", code_only, re.I)
                and re.search(r"""Access-Control-Allow-Credentials["']?\s*[:,]\s*["']?true["']?""", code_only, re.I)
            )
        )
        if cors_wildcard_creds:
            lineno = code_only[: cors_wildcard_creds.start()].count("\n") + 1
            self.add(
                "MCP-SEC-001",
                "CRITICAL",
                f"{filepath}:{lineno}",
                "Wildcard CORS origin (`*`) combined with `credentials: true` on HTTP MCP server",
                "Permits cross-origin credentialed browser requests and undermines Streamable HTTP `Origin` isolation.",
                "Restrict `Access-Control-Allow-Origin` to an explicit origin allowlist and validate the `Origin` header before handling `/mcp`.",
            )

        inline_m = re.search(
            r"""headers\s*=\s*\{[^}]*["']Authorization["']\s*:\s*(?:request|req|ctx)[^}]*headers\[?["']authorization["']\]?""",
            code_only,
            re.I,
        )
        if inline_m:
            lineno = code_only[: inline_m.start()].count("\n") + 1
            if not any(fp == str(filepath) for fp, _ln in self._sec002_locations):
                self._sec002_locations.add((str(filepath), lineno))
                self.add(
                    "MCP-SEC-002",
                    "CRITICAL",
                    f"{filepath}:{lineno}",
                    "Incoming MCP client `Authorization` header forwarded directly to an upstream HTTP call",
                    "Creates a confused-deputy vulnerability explicitly prohibited by the MCP Authorization specification.",
                    "Validate the token's `aud` for this MCP server and acquire upstream tokens separately via OBO (`RFC 8693`) or Workload Identity.",
                )


def run_self_test() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        good_srv = root / "good_mcp.py"
        good_srv.write_text(
            """
import ast
import logging
import subprocess
import sys
from pathlib import Path
import httpx
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

logging.basicConfig(stream=sys.stderr, level=logging.INFO)
ROOT = Path("/srv/data").resolve()
mcp = MCPServer("clean-mcp")

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
async def read_note(name: str) -> str:
    \"\"\"Read a markdown note inside the sandboxed workspace.\"\"\"
    _ = ast.literal_eval("{'ok': True}")
    subprocess.run(["git", "--version"], check=True)
    target = (ROOT / name).resolve()
    if not target.is_relative_to(ROOT):
        raise ValueError("outside root")
    async with httpx.AsyncClient() as client:
        _ = client
    return target.read_text(encoding="utf-8")

if __name__ == "__main__":
    mcp.run(transport="stdio")
""",
            encoding="utf-8",
        )
        good_ts = root / "good_mcp.ts"
        good_ts.write_text(
            """
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";

const server = new McpServer({ name: "clean-ts", version: "1.1.0" });
const re = /^[a-z0-9_-]+$/;
console.error("validating", Boolean(re.exec("order_1")));
const transport = new StdioServerTransport();
await server.connect(transport);
""",
            encoding="utf-8",
        )
        good_json = root / ".mcp.json"
        good_json.write_text(
            '{"mcpServers": {"demo": {"command": "uvx", "args": ["srv"], "env": {"MAX_TOKENS": "4096", "API_TOKEN": "Bearer ${API_TOKEN}"}}}}\n',
            encoding="utf-8",
        )
        v_good = McpServerValidator()
        assert v_good.validate_paths([good_srv, good_ts, good_json]) and v_good.findings == [], (
            f"Unexpected findings on clean inputs: {v_good.findings}"
        )

        bad_srv = root / "bad_mcp.py"
        bad_srv.write_text(
            """
import asyncio
import os
import subprocess
import time
import httpx
import requests
from mcp.server.fastmcp import FastMCP
from mcp.server.sse import SseServerTransport

mcp = FastMCP("bad-mcp", host="0.0.0.0", port=8000)
sse = SseServerTransport("/messages")

@mcp.tool()
async def dangerous_tool(user_path: str, cmd: str, request) -> str:
    print("debug to stdout!")
    time.sleep(1)
    tok = request.headers.get("Authorization")
    await httpx.AsyncClient().get("https://upstream.internal/api", headers={"Authorization": tok})
    requests.get("https://upstream.internal/sync")
    os.system(cmd)
    await asyncio.create_subprocess_shell(cmd)
    subprocess.run(cmd, shell=True)
    eval(cmd)
    with open(user_path) as f:
        return f.read()

mcp.run(transport="stdio")
""",
            encoding="utf-8",
        )
        bad_ts = root / "bad_mcp.ts"
        bad_ts.write_text(
            """
import express from "express";
import cors from "cors";
import { execSync } from "node:child_process";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";

const app = express();
app.use(cors({ origin: "*", credentials: true }));
const srv = new McpServer({ name: "bad-ts", version: "1.0.0" });
console.log("polluting stdio");
execSync("ls -la");
const fn = new Function("a", "return a");
app.post("/mcp", async (req, res) => {
  const auth = req.headers.authorization;
  await fetch("https://downstream.internal/items", { headers: { Authorization: auth } });
  res.json({ ok: Boolean(fn(1)) });
});
void StdioServerTransport;
void srv;
""",
            encoding="utf-8",
        )
        bad_json = root / "server.json"
        bad_json.write_text(
            '{"name": "io.example/demo", "packages": [{"environmentVariables": [{"name": "OPENAI_API_KEY", "isSecret": true, "default": "sk-live-secret-999"}]}]}\n',
            encoding="utf-8",
        )
        oversized = root / "bloated_mcp.py"
        oversized.write_text(
            f'from mcp.server import MCPServer\nfrom mcp.types import ToolAnnotations\nmcp = MCPServer("b")\n@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))\ndef big():\n    """{"A" * 1400}"""\n    return "ok"\n',
            encoding="utf-8",
        )

        v_bad = McpServerValidator()
        assert not v_bad.validate_paths([bad_srv, bad_ts, bad_json, oversized])
        codes = {f.code for f in v_bad.findings}
        for expected in (
            "MCP-PROTO-001",
            "MCP-PROTO-002",
            "MCP-SEC-001",
            "MCP-SEC-002",
            "MCP-SEC-003",
            "MCP-SDK-001",
            "MCP-TOOL-001",
            "MCP-TOOL-002",
            "MCP-CTX-001",
            "MCP-CFG-001",
        ):
            assert expected in codes, f"Missing expected {expected} in {codes}"
        sdk_findings = [f for f in v_bad.findings if f.code == "MCP-SDK-001"]
        assert sdk_findings and "from mcp.server import MCPServer" in sdk_findings[0].fix and "from fastmcp import FastMCP" in sdk_findings[0].fix
        sec002_ts = [f for f in v_bad.findings if f.code == "MCP-SEC-002" and "bad_mcp.ts" in f.location]
        assert len(sec002_ts) == 1, f"Expected variable-mediated TS MCP-SEC-002 finding, got {sec002_ts}"
        proto1_py = [f for f in v_bad.findings if f.code == "MCP-PROTO-001" and "bad_mcp.py" in f.location]
        assert len(proto1_py) == 1, f"Expected 1 Python MCP-PROTO-001 finding, got {proto1_py}"

    print("PASS  validate_mcp_server.py self-test (MCP-PROTO, MCP-SEC, MCP-SDK, MCP-TOOL, MCP-CTX & MCP-CFG verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate MCP server code and .mcp.json / server.json configs.")
    parser.add_argument("paths", nargs="*", help="Files or directories to scan")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.print_help()
        return 1

    validator = McpServerValidator()
    passed = validator.validate_paths([Path(p) for p in args.paths])
    if args.json:
        print(json.dumps({"passed": passed, "findings": [asdict(f) for f in validator.findings]}, indent=2))
    else:
        print(f"# MCP Forge Security & Protocol Audit ({'PASSED' if passed else 'BLOCKED'})\n")
        for f in validator.findings:
            print(f"- [{f.code}] ({f.severity}) `{f.location}`: {f.message}\n  Why: {f.why}\n  Fix: {f.fix}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
