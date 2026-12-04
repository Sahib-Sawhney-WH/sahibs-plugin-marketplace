#!/usr/bin/env python3
"""
MCP Forge Static Security, Protocol & Token-Budget Validator (v1.0.1)
Zero-dependency analyzer for Python, TypeScript/JS, C#, Go MCP servers and `.mcp.json` / `server.json`.

Enforces:
  - MCP-PROTO-001: `print(...)` / `sys.stdout.write` / `console.log` / `Console.WriteLine` / `fmt.Println` inside `stdio` MCP server
  - MCP-PROTO-002: Deprecated `2024-11-05` `SseServerTransport` or split `/sse` + `/messages` routes
  - MCP-SEC-001:   HTTP MCP server bound to `0.0.0.0` without OAuth / JWT / Bearer token verification
  - MCP-SEC-002:   Confused-deputy forwarding of incoming client `Authorization` token to upstream API
  - MCP-SEC-003:   `subprocess.*(..., shell=True)` or unguarded `open(param)` / `Path(param).read_text()` path traversal in `@mcp.tool`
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
from typing import Any, Iterable, List, Set

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", "bin", "obj"}
TARGET_EXTS = {".py", ".ts", ".js", ".cs", ".go", ".json"}
SENSITIVE_ENV_SUBSTRINGS = ("secret", "password", "passwd", "credential", "api_key", "apikey", "private_key", "authorization")
NON_SECRET_ENV_NAMES = {"max_tokens", "token_limit", "max_output_tokens", "timeout_key", "cache_key", "sort_key", "partition_key"}
ENV_PLACEHOLDER_ANYWHERE_RE = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_.:-]*\}|^<[A-Za-z0-9_-]+>$")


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


class McpServerValidator:
    def __init__(self) -> None:
        self.findings: List[McpFinding] = []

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
                "MCPServer",
                "mcp.server",
                "@modelcontextprotocol/",
                "McpServer",
                "NewMCPServer",
                "mcp.NewServer",
                "StdioServerTransport",
                "WithStdioServerTransport",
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

        # 2. Official MCP Registry `server.json` (`packages[].environmentVariables` & `remotes[].headers`)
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

        pure_http_only = ("streamable-http" in text) and not any(
            tok in text for tok in ('"stdio"', "'stdio'", "stdio_server", "MCP_TRANSPORT", ".run()")
        )
        has_safe_helper = any(
            isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(tok in n.name.lower() for tok in ("safe_resolve", "resolve_safe"))
            for n in ast.walk(tree)
        )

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
                    self._check_python_tool_fn(filepath, node, pure_http_only=pure_http_only, has_safe_helper=has_safe_helper)

        if not pure_http_only:
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and id(node) not in tool_call_ids:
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

            if cname.startswith("subprocess.") and any(
                kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                for kw in sub.keywords
            ):
                self.add(
                    "MCP-SEC-003",
                    "CRITICAL",
                    f"{filepath}:{sub.lineno}",
                    f"`{cname}(..., shell=True)` inside MCP tool `{fn.name}`",
                    "LLM-controlled tool arguments passed to a shell enable arbitrary command execution.",
                    "Pass a fixed argument list with `shell=False` and validate allowed arguments.",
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
        uses_stdio = "StdioServerTransport" in text
        for idx, raw in enumerate(text.splitlines(), start=1):
            line = re.sub(r"(?<!:)//.*", "", raw)
            if uses_stdio and "console.log(" in line:
                self.add(
                    "MCP-PROTO-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "`console.log(...)` writes to `stdout` in TypeScript `StdioServerTransport` server",
                    "Corrupts JSON-RPC frames over `stdio`.",
                    "Replace `console.log(...)` with `console.error(...)`.",
                )

    def _check_cs_mcp(self, filepath: Path, text: str) -> None:
        uses_stdio = "WithStdioServerTransport" in text
        for idx, raw in enumerate(text.splitlines(), start=1):
            line = re.sub(r"(?<!:)//.*", "", raw)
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
        for idx, raw in enumerate(text.splitlines(), start=1):
            line = re.sub(r"(?<!:)//.*", "", raw)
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
        code_lines = [re.sub(r"(?<!:)//.*", "", ln.split("#", 1)[0]) for ln in text.splitlines()]
        code_only = "\n".join(code_lines)

        if "SseServerTransport" in code_only or ('"/sse"' in code_only and '"/messages"' in code_only):
            self.add(
                "MCP-PROTO-002",
                "WARNING",
                f"{filepath}:1",
                "Deprecated `2024-11-05` SSE transport (`SseServerTransport` / split `/sse` + `/messages`) detected",
                "Legacy split SSE endpoints require sticky connections and were superseded by Streamable HTTP (`2025-06-18` / `2025-11-25`).",
                "Migrate to single-endpoint Streamable HTTP (`/mcp`, `StreamableHTTPServerTransport` / `transport=\"streamable-http\"`).",
            )

        binds_all = ('"0.0.0.0"' in code_only) or ("'0.0.0.0'" in code_only)
        has_auth = any(
            tok in code_only.lower()
            for tok in ("oauth", "jwt", "jwks", "verify_token", "tokenverifier", "authmiddleware", "bearer")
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

        if re.search(
            r"""headers\s*=\s*\{[^}]*["']Authorization["']\s*:\s*(?:request|req|ctx)[^}]*headers\[?["']authorization["']\]?""",
            code_only,
            re.I,
        ):
            self.add(
                "MCP-SEC-002",
                "CRITICAL",
                f"{filepath}:1",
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
import sys
import logging
from pathlib import Path
import httpx
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

logging.basicConfig(stream=sys.stderr, level=logging.INFO)
ROOT = Path("/srv/data").resolve()
mcp = FastMCP("clean-mcp", host="127.0.0.1", port=8000, stateless_http=True)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
async def read_note(name: str) -> str:
    \"\"\"Read a markdown note inside the sandboxed workspace.\"\"\"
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
        good_json = root / ".mcp.json"
        good_json.write_text(
            '{"mcpServers": {"demo": {"command": "uvx", "args": ["srv"], "env": {"MAX_TOKENS": "4096", "API_TOKEN": "Bearer ${API_TOKEN}"}}}}\n',
            encoding="utf-8",
        )
        v_good = McpServerValidator()
        assert v_good.validate_paths([good_srv, good_json]) and v_good.findings == [], f"Unexpected findings: {v_good.findings}"

        bad_srv = root / "bad_mcp.py"
        bad_srv.write_text(
            """
import subprocess
import time
import requests
from mcp.server.fastmcp import FastMCP
from mcp.server.sse import SseServerTransport

mcp = FastMCP("bad-mcp", host="0.0.0.0", port=8000)
sse = SseServerTransport("/messages")

@mcp.tool()
async def dangerous_tool(user_path: str, cmd: str, request) -> str:
    print("debug to stdout!")
    time.sleep(1)
    requests.get("https://upstream.internal/api", headers={"Authorization": request.headers["Authorization"]})
    subprocess.run(cmd, shell=True)
    with open(user_path) as f:
        return f.read()

mcp.run(transport="stdio")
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
            f'from mcp.server.fastmcp import FastMCP\nfrom mcp.types import ToolAnnotations\nmcp = FastMCP("b")\n@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))\ndef big():\n    """{"A" * 1400}"""\n    return "ok"\n',
            encoding="utf-8",
        )

        v_bad = McpServerValidator()
        assert not v_bad.validate_paths([bad_srv, bad_json, oversized])
        codes = {f.code for f in v_bad.findings}
        for expected in (
            "MCP-PROTO-001",
            "MCP-PROTO-002",
            "MCP-SEC-001",
            "MCP-SEC-002",
            "MCP-SEC-003",
            "MCP-TOOL-001",
            "MCP-TOOL-002",
            "MCP-CTX-001",
            "MCP-CFG-001",
        ):
            assert expected in codes, f"Missing expected {expected} in {codes}"
        # Verify zero duplicate MCP-PROTO-001 on bad_srv
        proto1 = [f for f in v_bad.findings if f.code == "MCP-PROTO-001"]
        assert len(proto1) == 1, f"Expected 1 MCP-PROTO-001 finding, got {proto1}"

    print("PASS  validate_mcp_server.py self-test (MCP-PROTO, MCP-SEC, MCP-TOOL, MCP-CTX & MCP-CFG verified)")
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
