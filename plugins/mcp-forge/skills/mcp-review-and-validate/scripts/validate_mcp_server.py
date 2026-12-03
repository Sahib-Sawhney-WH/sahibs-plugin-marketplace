#!/usr/bin/env python3
"""
MCP Forge Static Security, Protocol & Token-Budget Validator (v1.0)
Zero-dependency analyzer for Python, TypeScript/JS, C#, Go MCP servers and `.mcp.json` / `server.json`.

Enforces:
  - MCP-PROTO-001: `print(...)` / `sys.stdout.write` / `console.log` inside `stdio` MCP server
  - MCP-PROTO-002: Deprecated `2024-11-05` `SseServerTransport` or split `/sse` + `/messages` routes
  - MCP-SEC-001:   HTTP MCP server bound to `0.0.0.0` without auth / OAuth / Origin check
  - MCP-SEC-002:   Confused-deputy forwarding of incoming client `Authorization` token to upstream API
  - MCP-SEC-003:   `subprocess.*(..., shell=True)` or unguarded `open(param)` path traversal in `@mcp.tool`
  - MCP-TOOL-001:  `@mcp.tool` missing docstring or `annotations` (`readOnlyHint`/`destructiveHint`)
  - MCP-TOOL-002:  Blocking `requests.*` or `time.sleep(...)` inside `async def` MCP tool
  - MCP-CTX-001:   Oversized tool docstring/description (`> 1200` chars) bloating LLM context window
  - MCP-CFG-001:   Hardcoded plaintext secret/token inside `.mcp.json`, `claude_desktop_config.json`, or `server.json`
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
SENSITIVE_ENV_KEYS = ("key", "token", "secret", "password", "passwd", "credential")
ENV_PLACEHOLDER_RE = re.compile(r"^\$\{[A-Za-z_][A-Za-z0-9_.:-]*\}$|^<[A-Za-z0-9_-]+>$")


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
            if low_name in {".mcp.json", "mcp.json", "claude_desktop_config.json", "server.json"} or '"mcpServers"' in text:
                self._check_mcp_json(filepath, text)
            return

        looks_like_mcp = any(
            tok in text
            for tok in ("FastMCP", "mcp.server", "@modelcontextprotocol/sdk", "McpServer", "StdioServerTransport", "ModelContextProtocol")
        )
        if not looks_like_mcp:
            return

        if ext == ".py":
            self._check_python_mcp(filepath, text)
        elif ext in {".ts", ".js"}:
            self._check_ts_mcp(filepath, text)

        self._check_shared_mcp_patterns(filepath, text)

    def _check_mcp_json(self, filepath: Path, text: str) -> None:
        try:
            data = json.loads(text)
        except Exception as exc:  # noqa: BLE001
            self.add("PARSE-001", "CRITICAL", str(filepath), f"Invalid JSON in `{filepath.name}`: {exc}", "Host cannot load MCP config.", "Fix JSON syntax.")
            return

        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if isinstance(servers, dict):
            for sname, sdef in servers.items():
                if not isinstance(sdef, dict):
                    continue
                env_map = sdef.get("env")
                if isinstance(env_map, dict):
                    for ek, ev in env_map.items():
                        if any(tok in ek.lower() for tok in SENSITIVE_ENV_KEYS) and isinstance(ev, str):
                            val = ev.strip()
                            if val and not ENV_PLACEHOLDER_RE.match(val):
                                self.add(
                                    "MCP-CFG-001",
                                    "CRITICAL",
                                    f"{filepath}:mcpServers.{sname}.env.{ek}",
                                    f"Hardcoded secret literal in `.mcp.json` env `{ek}`",
                                    "Committing plaintext credentials in `.mcp.json` leaks keys to version control.",
                                    f"Replace literal value with `\"${{{ek}}}\"`.",
                                )

    def _check_python_mcp(self, filepath: Path, text: str) -> None:
        try:
            tree = ast.parse(text, filename=str(filepath))
        except SyntaxError as exc:
            self.add("PARSE-001", "CRITICAL", f"{filepath}:{exc.lineno or 1}", f"Python syntax error: {exc.msg}", "Cannot parse file.", "Fix syntax.")
            return

        uses_stdio = ('transport="stdio"' in text) or ("transport='stdio'" in text) or ("stdio_server" in text) or (".run()" in text and "streamable-http" not in text)

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                cname = _expr_name(node.func)
                if uses_stdio and cname in {"print", "sys.stdout.write"}:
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

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._check_python_tool_fn(filepath, node, text)

    def _check_python_tool_fn(self, filepath: Path, fn: ast.FunctionDef | ast.AsyncFunctionDef, full_text: str) -> None:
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
        has_annotations = isinstance(tool_dec, ast.Call) and any(kw.arg == "annotations" for kw in tool_dec.keywords)
        if not doc.strip() or not has_annotations:
            missing_parts = []
            if not doc.strip():
                missing_parts.append("docstring")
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
        elif len(doc) > 1200:
            self.add(
                "MCP-CTX-001",
                "WARNING",
                f"{filepath}:{fn.lineno}",
                f"MCP tool `{fn.name}` docstring is `{len(doc)}` chars (>1,200 chars)",
                "Oversized tool descriptions are re-sent in `tools/list` on every model turn, wasting context budget.",
                "Keep tool descriptions <= 350 tokens and move detailed playbooks to `skill://` or `docs://` MCP resources.",
            )

        param_names: Set[str] = {a.arg for a in fn.args.args}
        fn_src = ast.unparse(fn) if hasattr(ast, "unparse") else ""
        has_path_guard = ("is_relative_to" in fn_src) or ("safe_resolve" in full_text)

        for sub in ast.walk(fn):
            if not isinstance(sub, ast.Call):
                continue
            cname = _expr_name(sub.func)

            if cname in {"print", "sys.stdout.write"}:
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

            # Async blocking I/O check (MCP-TOOL-002)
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

            # Shell injection & path traversal check (MCP-SEC-003)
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

            if cname == "open" and sub.args and not has_path_guard:
                arg0 = sub.args[0]
                uses_param = any(isinstance(n, ast.Name) and n.id in param_names for n in ast.walk(arg0))
                if uses_param:
                    self.add(
                        "MCP-SEC-003",
                        "CRITICAL",
                        f"{filepath}:{sub.lineno}",
                        f"Unguarded `open(...)` on tool parameter in `{fn.name}` without `is_relative_to` containment",
                        "Allows `../../etc/passwd` or `.env` path traversal from prompt injection.",
                        "Canonicalize paths and assert `candidate.resolve().is_relative_to(WORKSPACE_ROOT)` before opening.",
                    )

    def _check_ts_mcp(self, filepath: Path, text: str) -> None:
        uses_stdio = "StdioServerTransport" in text
        for idx, raw in enumerate(text.splitlines(), start=1):
            line = raw.split("//", 1)[0]
            if uses_stdio and "console.log(" in line:
                self.add(
                    "MCP-PROTO-001",
                    "CRITICAL",
                    f"{filepath}:{idx}",
                    "`console.log(...)` writes to `stdout` in TypeScript `StdioServerTransport` server",
                    "Corrupts JSON-RPC frames over `stdio`.",
                    "Replace `console.log(...)` with `console.error(...)`.",
                )

    def _check_shared_mcp_patterns(self, filepath: Path, text: str) -> None:
        if "SseServerTransport" in text or ('"/sse"' in text and '"/messages"' in text):
            self.add(
                "MCP-PROTO-002",
                "WARNING",
                f"{filepath}:1",
                "Deprecated `2024-11-05` SSE transport (`SseServerTransport` / split `/sse` + `/messages`) detected",
                "Legacy split SSE endpoints require sticky connections and were superseded by Streamable HTTP (`2025-06-18+`).",
                "Migrate to single-endpoint Streamable HTTP (`/mcp`, `StreamableHTTPServerTransport` / `transport=\"streamable-http\"`).",
            )

        binds_all = ('"0.0.0.0"' in text) or ("'0.0.0.0'" in text)
        has_auth_or_origin = any(
            tok in text.lower()
            for tok in ("oauth", "jwt", "jwks", "verify_token", "tokenverifier", "authmiddleware", "allowed_origins", "headers.origin")
        )
        if binds_all and not has_auth_or_origin:
            self.add(
                "MCP-SEC-001",
                "CRITICAL",
                f"{filepath}:1",
                "HTTP MCP server binds `0.0.0.0` without OAuth/token verification or `Origin` validation",
                "Exposes MCP tools to unauthenticated network callers and browser DNS-rebinding attacks.",
                "Bind local servers to `127.0.0.1` + check `Origin`, or enforce OAuth 2.1 (`RFC 9728` / `RFC 8707` audience validation).",
            )

        # Confused-deputy client token passthrough check (MCP-SEC-002)
        if re.search(
            r"""headers\s*=\s*\{[^}]*["']Authorization["']\s*:\s*(?:request|req|ctx)[^}]*headers\[?["']authorization["']\]?""",
            text,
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
mcp = FastMCP("clean-mcp", stateless_http=True)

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
        v_good = McpServerValidator()
        assert v_good.validate_paths([good_srv]) and v_good.findings == [], f"Unexpected findings: {v_good.findings}"

        bad_srv = root / "bad_mcp.py"
        bad_srv.write_text(
            """
import subprocess
import time
import requests
from mcp.server.fastmcp import FastMCP
from mcp.server.sse import SseServerTransport

mcp = FastMCP("bad-mcp")
sse = SseServerTransport("/messages")

@mcp.tool()
async def dangerous_tool(user_path: str, cmd: str, request) -> str:
    print("debug to stdout!")
    time.sleep(1)
    requests.get("https://upstream.internal/api", headers={"Authorization": request.headers["Authorization"]})
    subprocess.run(cmd, shell=True)
    with open(user_path) as f:
        return f.read()

mcp.run(transport="streamable-http", host="0.0.0.0", port=8000)
""",
            encoding="utf-8",
        )
        bad_json = root / ".mcp.json"
        bad_json.write_text(
            '{"mcpServers": {"demo": {"command": "uvx", "args": ["srv"], "env": {"OPENAI_API_KEY": "sk-live-secret-999"}}}}\n',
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

    print("PASS  validate_mcp_server.py self-test (MCP-PROTO, MCP-SEC, MCP-TOOL, MCP-CTX & MCP-CFG verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate MCP server code and .mcp.json configs.")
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
