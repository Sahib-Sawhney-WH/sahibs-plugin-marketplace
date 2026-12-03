"""
End-to-End Pytest Suite for `plugins/mcp-forge` (`v1.0.0`)
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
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
    def test_clean_fastmcp_server_passes_with_zero_findings(self, temp_dir):
        srv = temp_dir / "clean_server.py"
        srv.write_text(
            """
import logging, sys
from pathlib import Path
import httpx
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

logging.basicConfig(stream=sys.stderr, level=logging.INFO)
ROOT = Path("/srv/safe").resolve()
mcp = FastMCP("orders", stateless_http=True)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
async def get_doc(rel_path: str) -> str:
    \"\"\"Read a sandboxed markdown document.\"\"\"
    target = (ROOT / rel_path).resolve()
    if not target.is_relative_to(ROOT):
        raise ValueError("traversal")
    async with httpx.AsyncClient() as c:
        _ = c
    return target.read_text(encoding="utf-8")

mcp.run(transport="stdio")
""",
            encoding="utf-8",
        )
        v = val_mod.McpServerValidator()
        assert v.validate_paths([srv])
        assert v.findings == []

    def test_catches_stdout_sse_0000_confused_deputy_traversal_shell_and_sync_io(self, temp_dir):
        bad = temp_dir / "bad_server.py"
        bad.write_text(
            """
import subprocess, time, requests
from mcp.server.fastmcp import FastMCP
from mcp.server.sse import SseServerTransport

mcp = FastMCP("bad")
legacy = SseServerTransport("/messages")

@mcp.tool()
async def pwn(user_file: str, cmd: str, request) -> str:
    print("stdout leak")
    time.sleep(1)
    requests.get("https://backend/api", headers={"Authorization": request.headers["Authorization"]})
    subprocess.Popen(cmd, shell=True)
    with open(user_file) as f:
        return f.read()

mcp.run(transport="streamable-http", host="0.0.0.0", port=8000)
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

    def test_catches_ts_stdio_console_log(self, temp_dir):
        ts = temp_dir / "index.ts"
        ts.write_text(
            'import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";\nconsole.log("oops");\n',
            encoding="utf-8",
        )
        v = val_mod.McpServerValidator()
        assert not v.validate_paths([ts])
        assert "MCP-PROTO-001" in {f.code for f in v.findings}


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
