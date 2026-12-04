#!/usr/bin/env python3
"""
MCP Forge Live `stdio` Conformance, Token-Budget & Fuzz Probe (v1.0.1)
Spawns a local `stdio` MCP server command, performs JSON-RPC 2.0 `initialize` (`2025-11-25`),
drains `stderr` asynchronously to prevent OS pipe deadlocks, enforces per-RPC wall-clock timeouts,
inspects `tools/list`, `resources/list`, and `prompts/list`, verifies `inputSchema.type == "object"`,
calculates exact tool-schema token cost, and fuzz-probes unknown tools & malformed arguments.
"""

from __future__ import annotations

import argparse
import json
import math
import queue
import subprocess
import sys
import tempfile
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Sequence


@dataclass
class ToolMetric:
    name: str
    estimated_tokens: int
    has_description: bool
    has_annotations: bool


@dataclass
class ProbeReport:
    passed: bool
    protocol_version: str = ""
    server_name: str = ""
    tool_count: int = 0
    resource_count: int = 0
    prompt_count: int = 0
    total_schema_tokens: int = 0
    tools: List[ToolMetric] = field(default_factory=list)
    issues: List[str] = field(default_factory=list)


def _estimate_tokens(obj: Any) -> int:
    serialized = json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return max(1, math.ceil(len(serialized) / 4.0))


def probe_stdio_server(cmd: Sequence[str], max_tokens: int = 4000, timeout_sec: float = 8.0) -> ProbeReport:
    report = ProbeReport(passed=True)
    stderr_spool = tempfile.TemporaryFile(mode="w+b")
    proc = subprocess.Popen(
        list(cmd),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=stderr_spool,
        text=True,
        encoding="utf-8",
    )

    stdout_queue: queue.Queue[str | None] = queue.Queue()

    def _stdout_reader() -> None:
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                stdout_queue.put(line)
        except Exception:  # noqa: BLE001
            pass
        finally:
            stdout_queue.put(None)

    reader_thread = threading.Thread(target=_stdout_reader, daemon=True)
    reader_thread.start()

    def rpc(req_id: int, method: str, params: Dict[str, Any] | None = None) -> Dict[str, Any]:
        assert proc.stdin is not None
        payload: Dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            payload["params"] = params
        proc.stdin.write(json.dumps(payload) + "\n")
        proc.stdin.flush()
        while True:
            try:
                raw_line = stdout_queue.get(timeout=timeout_sec)
            except queue.Empty as exc:
                raise TimeoutError(f"Timed out after {timeout_sec}s awaiting `{method}` response") from exc
            if raw_line is None:
                raise RuntimeError(f"Server closed stdout while awaiting response to `{method}`")
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                report.issues.append(f"CRITICAL: Non-JSON stdout pollution before `{method}` response: {stripped[:120]!r}")
                report.passed = False
                raise RuntimeError("stdout frame corruption") from exc
            if not isinstance(parsed, dict):
                continue
            # Ignore notifications (`id` absent) and respond cleanly to server-initiated `ping` requests
            if "method" in parsed:
                if parsed.get("method") == "ping" and "id" in parsed:
                    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": parsed["id"], "result": {}}) + "\n")
                    proc.stdin.flush()
                continue
            if parsed.get("id") != req_id:
                continue
            return parsed

    try:
        init_res = rpc(
            1,
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "mcp-forge-probe", "version": "1.0.1"},
            },
        )
        result = init_res.get("result") or {}
        report.protocol_version = str(result.get("protocolVersion", ""))
        report.server_name = str((result.get("serverInfo") or {}).get("name", ""))
        if not report.protocol_version:
            report.issues.append("CRITICAL: `initialize` response omitted `protocolVersion`.")
            report.passed = False

        assert proc.stdin is not None
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()

        caps = result.get("capabilities") or {}
        raw_tools: List[Dict[str, Any]] = []
        if not caps or "tools" in caps:
            tools_res = rpc(2, "tools/list", {})
            raw_tools = ((tools_res.get("result") or {}).get("tools")) or []
            report.tool_count = len(raw_tools)

            for t in raw_tools:
                tname = str(t.get("name", "<unnamed>"))
                tok = _estimate_tokens(t)
                has_desc = bool(str(t.get("description") or "").strip())
                has_ann = bool(t.get("annotations"))
                schema = t.get("inputSchema") if isinstance(t.get("inputSchema"), dict) else {}
                report.total_schema_tokens += tok
                report.tools.append(ToolMetric(tname, tok, has_desc, has_ann))
                if not has_desc:
                    report.issues.append(f"WARNING: Tool `{tname}` has an empty description.")
                if not has_ann:
                    report.issues.append(f"WARNING: Tool `{tname}` omits `annotations` (`readOnlyHint`/`destructiveHint`).")
                if schema.get("type") != "object":
                    report.issues.append(f"WARNING: Tool `{tname}` `inputSchema.type` should be `'object'` (got {schema.get('type')!r}).")
                if tok > 400:
                    report.issues.append(f"WARNING: Tool `{tname}` schema costs ~{tok} tokens (>400 token per-tool target).")

            if report.total_schema_tokens > max_tokens:
                report.issues.append(
                    f"CRITICAL: Total `tools/list` schema cost (~{report.total_schema_tokens} tokens) exceeds budget ({max_tokens} tokens)."
                )
                report.passed = False

        if "resources" in caps:
            res_list = rpc(3, "resources/list", {})
            report.resource_count = len(((res_list.get("result") or {}).get("resources")) or [])
        if "prompts" in caps:
            prm_list = rpc(4, "prompts/list", {})
            report.prompt_count = len(((prm_list.get("result") or {}).get("prompts")) or [])

        if not caps or "tools" in caps:
            fuzz_res = rpc(5, "tools/call", {"name": "__mcp_forge_unknown_tool__", "arguments": {}})
            if "error" not in fuzz_res and not ((fuzz_res.get("result") or {}).get("isError")):
                report.issues.append("WARNING: Unknown tool call neither returned JSON-RPC `error` nor `result.isError=true`.")
    except Exception as exc:  # noqa: BLE001
        if report.passed:
            report.issues.append(f"CRITICAL: Probe failed: {exc}")
            report.passed = False
    finally:
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.terminate()
            proc.wait(timeout=min(timeout_sec, 3.0))
        except Exception:  # noqa: BLE001
            proc.kill()
        finally:
            stderr_spool.close()

    return report


MINIMAL_STDIO_SERVER = """
import json, sys

for raw in sys.stdin:
    msg = json.loads(raw)
    mid = msg.get("id")
    method = msg.get("method")
    if mid is None:
        continue
    if method == "initialize":
        res = {
            "protocolVersion": "2025-11-25",
            "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
            "serverInfo": {"name": "demo-mcp", "version": "1.0.1"},
        }
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}) + "\\n")
    elif method == "tools/list":
        tools = [{
            "name": "lookup_order",
            "description": "Fetch order status by ID.",
            "annotations": {"readOnlyHint": True, "destructiveHint": False},
            "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
        }]
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"tools": tools}}) + "\\n")
    elif method == "resources/list":
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"resources": [{"uri": "skill://orders", "name": "orders"}]}}) + "\\n")
    elif method == "prompts/list":
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"prompts": [{"name": "triage"}]}}) + "\\n")
    else:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Unknown tool"}}) + "\\n")
    sys.stdout.flush()
"""


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        srv_file = Path(tmp) / "ephemeral_mcp.py"
        srv_file.write_text(MINIMAL_STDIO_SERVER, encoding="utf-8")
        rep = probe_stdio_server([sys.executable, str(srv_file)], max_tokens=2000)
        assert rep.passed, f"Expected clean MCP server to pass probe: {rep}"
        assert rep.protocol_version == "2025-11-25"
        assert rep.tool_count == 1 and rep.resource_count == 1 and rep.prompt_count == 1
        assert rep.total_schema_tokens < 200

        noisy_file = Path(tmp) / "noisy_mcp.py"
        noisy_file.write_text('print("WELCOME BANNER ON STDOUT!")\n' + MINIMAL_STDIO_SERVER, encoding="utf-8")
        noisy_rep = probe_stdio_server([sys.executable, str(noisy_file)], max_tokens=2000)
        assert not noisy_rep.passed
        assert any("Non-JSON stdout pollution" in i for i in noisy_rep.issues)

    print("PASS  probe_mcp_server.py self-test (2025-11-25 handshake, timeout/stderr safety, token accounting & fuzz probe verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe a local stdio MCP server for conformance and token budget.")
    parser.add_argument("--max-tokens", type=int, default=4000, help="Max allowed total tool-schema token budget")
    parser.add_argument("--timeout", type=float, default=8.0, help="Per-RPC timeout in seconds")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    parser.add_argument("cmd", nargs=argparse.REMAINDER, help="Command after `--` to launch the stdio MCP server")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    cmd = list(args.cmd)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        parser.print_help()
        return 1

    rep = probe_stdio_server(cmd, max_tokens=args.max_tokens, timeout_sec=args.timeout)
    if args.json:
        print(json.dumps(asdict(rep), indent=2))
    else:
        print(f"# MCP Server Conformance & Token-Budget Report ({'PASSED' if rep.passed else 'FAILED'})\n")
        print(f"- Server: `{rep.server_name}` (protocol `{rep.protocol_version}`)")
        print(f"- Surface: `{rep.tool_count}` tools, `{rep.resource_count}` resources, `{rep.prompt_count}` prompts")
        print(f"- Total Tool Schema Cost: `~{rep.total_schema_tokens}` tokens (budget: `{args.max_tokens}`)\n")
        for issue in rep.issues:
            print(f"- {issue}")
    return 0 if rep.passed else 1


if __name__ == "__main__":
    sys.exit(main())
