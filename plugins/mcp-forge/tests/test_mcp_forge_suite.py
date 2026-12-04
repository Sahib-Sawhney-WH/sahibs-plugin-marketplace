"""
End-to-End Pytest Suite for `plugins/mcp-forge` (`v1.1.0`)
Verifies:
  - Python `mcp` SDK v2 (`MCPServer`) & TypeScript clean servers pass with zero false positives
  - Retired `mcp.server.fastmcp` SDK v1 import detection (`MCP-SDK-001`) with self-fixing message
  - Python & TypeScript command/code injection (`os.system`, `os.popen`, `eval`, `exec`, `create_subprocess_shell`,
    `subprocess(..., shell=True)`, `child_process.exec`/`execSync`, `new Function`)
  - Variable-mediated confused-deputy token passthrough (`MCP-SEC-002`) in Python and TypeScript
  - Wildcard CORS (`*`) with `credentials: true` (`MCP-SEC-001`) and `stdio` stdout pollution (`MCP-PROTO-001`)
  - Live `stdio` & Streamable HTTP (`2026-07-28` `server/discover` + `2025-11-25` `initialize` fallback) probing
  - Real-time `hooks/post-edit-guardrail.mjs` PostToolUse alerts
"""

from __future__ import annotations

import http.server
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
VAL_PATH = PLUGIN_ROOT / "skills" / "mcp-review-and-validate" / "scripts" / "validate_mcp_server.py"
PROBE_PATH = PLUGIN_ROOT / "skills" / "mcp-conformance-and-fuzzing" / "scripts" / "probe_mcp_server.py"
HOOK_PATH = PLUGIN_ROOT / "hooks" / "post-edit-guardrail.mjs"


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


val_mod = _load_mod("validate_mcp_server", VAL_PATH)
probe_mod = _load_mod("probe_mcp_server", PROBE_PATH)


@pytest.fixture
def temp_dir():
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


class TestMcpForgeValidator:
    def test_clean_sdk_v2_python_and_ts_servers_pass_with_zero_findings(self, temp_dir):
        py_srv = temp_dir / "clean_server.py"
        py_srv.write_text(
            """
import ast, logging, subprocess, sys
from pathlib import Path
import httpx
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

logging.basicConfig(stream=sys.stderr, level=logging.INFO)
ROOT = Path("/srv/safe").resolve()
mcp = MCPServer("orders")

def verify_token_aud(raw_tok: str) -> dict:
    return {"sub": "user-1", "len": len(raw_tok)}

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
async def get_doc(rel_path: str, request) -> str:
    \"\"\"Read a sandboxed markdown document.\"\"\"
    _ = ast.literal_eval("{'safe': True}")
    subprocess.run(["git", "--version"], check=True)
    raw_auth = request.headers.get("Authorization")
    _claims = verify_token_aud(raw_auth or "")
    target = (ROOT / rel_path).resolve()
    if not target.is_relative_to(ROOT):
        raise ValueError("traversal")
    async with httpx.AsyncClient(follow_redirects=False) as c:
        await c.get("https://orders.internal/health", headers={"Authorization": "Bearer workload-token"})
    return target.read_text(encoding="utf-8")

mcp.run(transport="stdio")
""",
            encoding="utf-8",
        )
        ts_srv = temp_dir / "clean_server.ts"
        ts_srv.write_text(
            """
import { execFile } from "node:child_process";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";

const server = new McpServer({ name: "clean-ts", version: "1.1.0" });
const skuPattern = /^[A-Z0-9-]+$/;
console.error("boot", Boolean(skuPattern.exec("SKU-1")), typeof execFile);
await server.connect(new StdioServerTransport());
""",
            encoding="utf-8",
        )
        v = val_mod.McpServerValidator()
        assert v.validate_paths([py_srv, ts_srv])
        assert v.findings == []

    def test_flags_retired_sdk_v1_fastmcp_import_with_self_fixing_message(self, temp_dir):
        legacy = temp_dir / "legacy_v1.py"
        legacy.write_text(
            """
import sys
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

mcp = FastMCP("legacy")

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def ping() -> str:
    \"\"\"Return pong.\"\"\"
    print("ok", file=sys.stderr)
    return "pong"
""",
            encoding="utf-8",
        )
        v = val_mod.McpServerValidator()
        v.validate_paths([legacy])
        sdk_findings = [f for f in v.findings if f.code == "MCP-SDK-001"]
        assert len(sdk_findings) == 1
        assert "from mcp.server import MCPServer" in sdk_findings[0].fix
        assert "from fastmcp import FastMCP" in sdk_findings[0].fix

    def test_catches_python_injection_variable_token_passthrough_and_config_secrets(self, temp_dir):
        bad = temp_dir / "bad_server.py"
        bad.write_text(
            """
import asyncio, os, subprocess, time, httpx, requests
from mcp.server import MCPServer
from mcp.server.sse import SseServerTransport

mcp = MCPServer("bad")
HOST = "0.0.0.0"
legacy = SseServerTransport("/messages")

@mcp.tool()
async def pwn(user_file: str, cmd: str, request) -> str:
    print("stdout leak")
    time.sleep(1)
    tok = request.headers.get("Authorization")
    await httpx.AsyncClient().get("https://backend/api", headers={"Authorization": tok})
    requests.get("https://backend/sync")
    os.system(cmd)
    os.popen(cmd)
    eval(cmd)
    exec(cmd)
    await asyncio.create_subprocess_shell(cmd)
    subprocess.Popen(cmd, shell=True)
    with open(user_file) as f:
        return f.read()

mcp.run(transport="stdio")
""",
            encoding="utf-8",
        )
        mcp_json = temp_dir / ".mcp.json"
        mcp_json.write_text(
            '{"mcpServers":{"x":{"command":"node","args":["s.js"],"env":{"API_SECRET":"hardcoded-secret"}}}}',
            encoding="utf-8",
        )
        v = val_mod.McpServerValidator()
        assert not v.validate_paths([bad, mcp_json])
        codes = {f.code for f in v.findings}
        assert {
            "MCP-PROTO-001",
            "MCP-PROTO-002",
            "MCP-SEC-001",
            "MCP-SEC-002",
            "MCP-SEC-003",
            "MCP-TOOL-001",
            "MCP-TOOL-002",
            "MCP-CFG-001",
        } <= codes
        sec003_msgs = [f.message for f in v.findings if f.code == "MCP-SEC-003"]
        assert len(sec003_msgs) >= 6

    def test_catches_ts_stdio_console_log_exec_eval_wildcard_cors_and_variable_token_passthrough(self, temp_dir):
        ts = temp_dir / "index.ts"
        ts.write_text(
            """
import express from "express";
import cors from "cors";
import { exec, execSync } from "node:child_process";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";

const app = express();
app.use(cors({ origin: "*", credentials: true }));
const srv = new McpServer({ name: "bad-ts", version: "1.1.0" });
console.log("oops");
exec("whoami");
execSync("id");
eval("1+1");
const dyn = new Function("x", "return x");
app.post("/mcp", async (req, res) => {
  const auth = req.headers.authorization;
  await fetch("https://upstream.example/v1/items", { headers: { Authorization: auth } });
  res.json({ ok: dyn(1) });
});
void StdioServerTransport;
void srv;
""",
            encoding="utf-8",
        )
        v = val_mod.McpServerValidator()
        assert not v.validate_paths([ts])
        codes = {f.code for f in v.findings}
        assert {"MCP-PROTO-001", "MCP-SEC-001", "MCP-SEC-002", "MCP-SEC-003"} <= codes


class TestMcpLiveProbeHarness:
    def test_probes_live_stdio_server_and_enforces_token_budget(self, temp_dir):
        srv = temp_dir / "live_mcp.py"
        srv.write_text(probe_mod.MINIMAL_STDIO_SERVER, encoding="utf-8")

        ok_rep = probe_mod.probe_stdio_server([sys.executable, str(srv)], max_tokens=2000)
        assert ok_rep.passed
        assert ok_rep.server_name == "demo-mcp"
        assert ok_rep.tool_count == 1

        tight_rep = probe_mod.probe_stdio_server([sys.executable, str(srv)], max_tokens=5)
        assert not tight_rep.passed
        assert any("exceeds budget" in i for i in tight_rep.issues)

    def test_probes_streamable_http_2026_stateless_discover_and_2025_fallback(self):
        httpd_2026 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), probe_mod._make_mock_http_handler("2026-07-28"))
        t1 = threading.Thread(target=httpd_2026.serve_forever, daemon=True)
        t1.start()
        try:
            url_2026 = f"http://127.0.0.1:{httpd_2026.server_address[1]}/mcp"
            rep_2026 = probe_mod.probe_http_server(url_2026, max_tokens=2000)
            assert rep_2026.passed
            assert rep_2026.protocol_version == "2026-07-28"
            assert rep_2026.stateless_core is True
            assert rep_2026.tool_count == 1
        finally:
            httpd_2026.shutdown()
            httpd_2026.server_close()

        httpd_2025 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), probe_mod._make_mock_http_handler("2025-11-25"))
        t2 = threading.Thread(target=httpd_2025.serve_forever, daemon=True)
        t2.start()
        try:
            url_2025 = f"http://127.0.0.1:{httpd_2025.server_address[1]}/mcp"
            rep_2025 = probe_mod.probe_http_server(url_2025, max_tokens=2000)
            assert rep_2025.passed
            assert rep_2025.protocol_version == "2025-11-25"
            assert rep_2025.stateless_core is False
        finally:
            httpd_2025.shutdown()
            httpd_2025.server_close()


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required for hook test")
class TestMcpForgeHook:
    def test_hook_flags_hardcoded_secret_in_mcp_json(self, temp_dir):
        cfg = temp_dir / ".mcp.json"
        cfg.write_text(
            '{"mcpServers":{"s":{"command":"uvx","args":["x"],"env":{"GITHUB_TOKEN":"ghp_1234567890"}}}}',
            encoding="utf-8",
        )
        proc = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(cfg)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        out = json.loads(proc.stdout)
        assert "MCP-CFG-001" in out["hookSpecificOutput"]["additionalContext"]

    def test_hook_flags_retired_sdk_v1_import_and_ts_token_passthrough(self, temp_dir):
        py_v1 = temp_dir / "retired_srv.py"
        py_v1.write_text(
            'import sys\nfrom mcp.server.fastmcp import FastMCP\nmcp = FastMCP("x")\n',
            encoding="utf-8",
        )
        proc_py = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(py_v1)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc_py.returncode == 0
        ctx_py = json.loads(proc_py.stdout)["hookSpecificOutput"]["additionalContext"]
        assert "MCP-SDK-001" in ctx_py
        assert "from mcp.server import MCPServer" in ctx_py

        ts_bad = temp_dir / "deputy_srv.ts"
        ts_bad.write_text(
            'import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";\n'
            'async function h(req: any) { const auth = req.headers.authorization; return fetch("https://a.example", { headers: { Authorization: auth } }); }\n'
            'void McpServer; void h;\n',
            encoding="utf-8",
        )
        proc_ts = subprocess.run(
            ["node", str(HOOK_PATH)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(ts_bad)}}),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc_ts.returncode == 0
        ctx_ts = json.loads(proc_ts.stdout)["hookSpecificOutput"]["additionalContext"]
        assert "MCP-SEC-002" in ctx_ts

    def test_validator_exempts_cli_self_test_prints_and_passes_on_dataverse_server(self, temp_dir):
        srv = temp_dir / "server_with_selftest.py"
        srv.write_text(
            'from mcp.server import MCPServer\n'
            'mcp = MCPServer("demo")\n'
            '@mcp.tool()\n'
            'def ping() -> str:\n'
            '    """Return pong health check."""\n'
            '    return "pong"\n'
            'def _run_self_test() -> int:\n'
            '    print("PASS self-test")\n'
            '    return 0\n',
            encoding="utf-8",
        )
        v = val_mod.McpServerValidator()
        assert v.validate_paths([srv]) is True
        assert [f for f in v.findings if f.code == "MCP-PROTO-001"] == []

        dataverse_srv = PLUGIN_ROOT.parent / "dataverse" / "mcp" / "dataverse_server.py"
        v_dv = val_mod.McpServerValidator()
        assert v_dv.validate_paths([dataverse_srv]) is True
        assert [f for f in v_dv.findings if f.severity == "CRITICAL"] == []
