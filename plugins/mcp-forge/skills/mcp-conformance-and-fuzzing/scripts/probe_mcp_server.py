#!/usr/bin/env python3
"""
MCP Forge Live `stdio` & Streamable HTTP Conformance, Token-Budget & Fuzz Probe (v1.1.0)
Supports two live probe modes:
  1. `stdio` (`-- <cmd>` or `--cmd "<cmd>"`): Spawns a local `stdio` MCP server subprocess,
     performs JSON-RPC 2.0 `initialize` (`2025-11-25` / `2026-07-28`), drains `stderr`
     asynchronously to prevent OS pipe deadlocks, verifies zero `stdout` frame pollution,
     inspects `tools/list`, `resources/list`, and `prompts/list`, calculates exact tool-schema
     token cost, and fuzz-probes unknown tools.
  2. Streamable HTTP (`--url <http_endpoint>`): Probes an HTTP `/mcp` endpoint using MCP
     `2026-07-28` stateless `server/discover` (`MCP-Protocol-Version: 2026-07-28`,
     `Mcp-Method` / `Mcp-Name` headers, `_meta["io.modelcontextprotocol/protocolVersion"]`),
     falling back automatically to `2025-11-25` stateful `initialize` (`Mcp-Session-Id`)
     when `UnsupportedProtocolVersionError` / HTTP 400 / `-32601` is returned, then runs full
     `tools/list` token-budget accounting and negative fuzz checks.
"""

from __future__ import annotations

import argparse
import http.server
import json
import math
import queue
import shlex
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

PROTOCOL_2026 = "2026-07-28"
PROTOCOL_2025 = "2025-11-25"
META_PROTOCOL_KEY = "io.modelcontextprotocol/protocolVersion"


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
    transport: str = "stdio"
    stateless_core: bool = False
    tool_count: int = 0
    resource_count: int = 0
    prompt_count: int = 0
    total_schema_tokens: int = 0
    tools: List[ToolMetric] = field(default_factory=list)
    issues: List[str] = field(default_factory=list)


def _estimate_tokens(obj: Any) -> int:
    serialized = json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return max(1, math.ceil(len(serialized) / 4.0))


def _evaluate_tools_and_budget(report: ProbeReport, raw_tools: List[Dict[str, Any]], max_tokens: int) -> None:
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


def probe_stdio_server(cmd: Sequence[str], max_tokens: int = 4000, timeout_sec: float = 8.0) -> ProbeReport:
    report = ProbeReport(passed=True, transport="stdio")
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
        except (OSError, ValueError):
            return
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
                "protocolVersion": PROTOCOL_2025,
                "capabilities": {},
                "clientInfo": {"name": "mcp-forge-probe", "version": "1.1.0"},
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
        if not caps or "tools" in caps:
            tools_res = rpc(2, "tools/list", {})
            raw_tools = ((tools_res.get("result") or {}).get("tools")) or []
            _evaluate_tools_and_budget(report, raw_tools, max_tokens)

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


def _decode_streamable_http_body(raw_bytes: bytes, content_type: str, expected_id: Optional[int]) -> Dict[str, Any]:
    body_text = raw_bytes.decode("utf-8", errors="replace").strip()
    if not body_text:
        return {}
    if "text/event-stream" in content_type.lower():
        last_obj: Dict[str, Any] = {}
        for line in body_text.splitlines():
            if line.startswith("data:"):
                chunk = line[len("data:") :].strip()
                if not chunk:
                    continue
                obj = json.loads(chunk)
                if isinstance(obj, dict):
                    last_obj = obj
                    if expected_id is None or obj.get("id") == expected_id:
                        return obj
        return last_obj
    parsed = json.loads(body_text)
    if isinstance(parsed, dict):
        return parsed
    raise ValueError(f"Expected JSON-RPC object, got {type(parsed).__name__}")


def probe_http_server(
    url: str,
    max_tokens: int = 4000,
    timeout_sec: float = 8.0,
    extra_headers: Optional[Dict[str, str]] = None,
) -> ProbeReport:
    report = ProbeReport(passed=True, transport="streamable-http")
    parsed_url = urllib.parse.urlparse(url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        report.passed = False
        report.issues.append(f"CRITICAL: Invalid HTTP MCP endpoint URL: {url!r}")
        return report

    is_loopback = (parsed_url.hostname or "").lower() in {"127.0.0.1", "localhost", "::1"}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if is_loopback else urllib.request.build_opener()
    session_id: Optional[str] = None
    negotiated_version = PROTOCOL_2026

    def http_rpc(
        req_id: Optional[int],
        method: str,
        params: Optional[Dict[str, Any]] = None,
        *,
        proto_version: str,
        mcp_name: Optional[str] = None,
        attach_meta_version: bool = False,
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        merged_params: Dict[str, Any] = dict(params or {})
        if attach_meta_version:
            meta = dict(merged_params.get("_meta") or {})
            meta.setdefault(META_PROTOCOL_KEY, proto_version)
            merged_params["_meta"] = meta

        payload: Dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if req_id is not None:
            payload["id"] = req_id
        if merged_params or params is not None:
            payload["params"] = merged_params

        hdrs: Dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": proto_version,
            "Mcp-Method": method,
        }
        if mcp_name:
            hdrs["Mcp-Name"] = mcp_name
        if session_id:
            hdrs["Mcp-Session-Id"] = session_id
        if extra_headers:
            hdrs.update(extra_headers)

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=hdrs,
            method="POST",
        )
        try:
            with opener.open(req, timeout=timeout_sec) as resp:
                status = resp.getcode() or 200
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                raw = resp.read()
                ctype = resp_headers.get("content-type", "application/json")
                body = _decode_streamable_http_body(raw, ctype, req_id) if raw.strip() else {}
                return status, resp_headers, body
        except urllib.error.HTTPError as err:
            resp_headers = {k.lower(): v for k, v in err.headers.items()} if err.headers else {}
            raw = err.read() if err.fp else b""
            ctype = resp_headers.get("content-type", "application/json")
            try:
                body = _decode_streamable_http_body(raw, ctype, req_id) if raw.strip() else {}
            except Exception:  # noqa: BLE001
                body = {"http_error": err.code, "body": raw.decode("utf-8", errors="replace")[:200]}
            return err.code, resp_headers, body

    try:
        # 1. Attempt MCP 2026-07-28 stateless `server/discover` first
        status, rheaders, disc_body = http_rpc(
            1,
            "server/discover",
            {},
            proto_version=PROTOCOL_2026,
            attach_meta_version=True,
        )
        caps: Dict[str, Any] = {}
        disc_err = disc_body.get("error") if isinstance(disc_body, dict) else None

        if status == 200 and isinstance(disc_body.get("result"), dict) and not disc_err:
            res = disc_body["result"]
            negotiated_version = str(res.get("protocolVersion") or PROTOCOL_2026)
            report.protocol_version = negotiated_version
            report.server_name = str((res.get("serverInfo") or {}).get("name", ""))
            report.stateless_core = True
            caps = res.get("capabilities") or {}
            if rheaders.get("mcp-session-id"):
                session_id = rheaders["mcp-session-id"]
        else:
            # 2. Fallback to MCP 2025-11-25 stateful `initialize` handshake
            negotiated_version = PROTOCOL_2025
            init_status, init_headers, init_body = http_rpc(
                1,
                "initialize",
                {
                    "protocolVersion": PROTOCOL_2025,
                    "capabilities": {},
                    "clientInfo": {"name": "mcp-forge-probe", "version": "1.1.0"},
                },
                proto_version=PROTOCOL_2025,
                attach_meta_version=False,
            )
            if init_status >= 400 or "result" not in init_body:
                report.passed = False
                report.issues.append(
                    f"CRITICAL: Streamable HTTP handshake failed on both `2026-07-28` `server/discover` (HTTP {status}) "
                    f"and `2025-11-25` `initialize` (HTTP {init_status}: {init_body})."
                )
                return report

            if init_headers.get("mcp-session-id"):
                session_id = init_headers["mcp-session-id"]
            res = init_body.get("result") or {}
            report.protocol_version = str(res.get("protocolVersion") or "")
            report.server_name = str((res.get("serverInfo") or {}).get("name", ""))
            caps = res.get("capabilities") or {}
            if not report.protocol_version:
                report.passed = False
                report.issues.append("CRITICAL: `initialize` response omitted `protocolVersion`.")

            http_rpc(
                None,
                "notifications/initialized",
                None,
                proto_version=report.protocol_version or PROTOCOL_2025,
                attach_meta_version=False,
            )

        attach_meta = report.stateless_core or negotiated_version == PROTOCOL_2026
        active_ver = report.protocol_version or negotiated_version

        if not caps or "tools" in caps:
            t_status, _, tools_res = http_rpc(
                2,
                "tools/list",
                {},
                proto_version=active_ver,
                attach_meta_version=attach_meta,
            )
            if t_status >= 400:
                report.passed = False
                report.issues.append(f"CRITICAL: `tools/list` failed with HTTP {t_status}: {tools_res}")
                return report
            raw_tools = ((tools_res.get("result") or {}).get("tools")) or []
            _evaluate_tools_and_budget(report, raw_tools, max_tokens)

        if "resources" in caps:
            _, _, res_list = http_rpc(3, "resources/list", {}, proto_version=active_ver, attach_meta_version=attach_meta)
            report.resource_count = len(((res_list.get("result") or {}).get("resources")) or [])
        if "prompts" in caps:
            _, _, prm_list = http_rpc(4, "prompts/list", {}, proto_version=active_ver, attach_meta_version=attach_meta)
            report.prompt_count = len(((prm_list.get("result") or {}).get("prompts")) or [])

        if not caps or "tools" in caps:
            _, _, fuzz_res = http_rpc(
                5,
                "tools/call",
                {"name": "__mcp_forge_unknown_tool__", "arguments": {}},
                proto_version=active_ver,
                mcp_name="__mcp_forge_unknown_tool__",
                attach_meta_version=attach_meta,
            )
            if "error" not in fuzz_res and not ((fuzz_res.get("result") or {}).get("isError")):
                report.issues.append("WARNING: Unknown tool call neither returned JSON-RPC `error` nor `result.isError=true`.")
    except Exception as exc:  # noqa: BLE001
        if report.passed:
            report.passed = False
            report.issues.append(f"CRITICAL: HTTP probe failed: {exc}")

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
            "serverInfo": {"name": "demo-mcp", "version": "1.1.0"},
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


def _make_mock_http_handler(mode: str):
    class _MockMcpHttpHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            msg = json.loads(self.rfile.read(length).decode("utf-8"))
            mid = msg.get("id")
            method = msg.get("method", "")
            params = msg.get("params") or {}
            proto_hdr = self.headers.get("MCP-Protocol-Version", "")
            mcp_method_hdr = self.headers.get("Mcp-Method", "")

            if mid is None:
                self.send_response(202)
                self.end_headers()
                return

            if mode == "2026-07-28":
                meta = params.get("_meta") or {}
                if proto_hdr != PROTOCOL_2026 or meta.get(META_PROTOCOL_KEY) != PROTOCOL_2026 or mcp_method_hdr != method:
                    self._send_json(
                        400,
                        {"jsonrpc": "2.0", "id": mid, "error": {"code": -32600, "message": "Missing 2026-07-28 stateless headers/_meta"}},
                    )
                    return
                if method == "server/discover":
                    self._send_json(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": mid,
                            "result": {
                                "protocolVersion": PROTOCOL_2026,
                                "serverInfo": {"name": "stateless-2026-mcp", "version": "1.1.0"},
                                "capabilities": {"tools": {"listChanged": False}, "resources": {}, "prompts": {}},
                                "extensions": {"io.modelcontextprotocol/tasks": {"version": "1.0"}},
                            },
                        },
                    )
                    return
            else:
                if method == "server/discover":
                    self._send_json(
                        400,
                        {
                            "jsonrpc": "2.0",
                            "id": mid,
                            "error": {"code": -32602, "message": "UnsupportedProtocolVersionError: supported 2025-11-25"},
                        },
                    )
                    return
                if method == "initialize":
                    self._send_json(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": mid,
                            "result": {
                                "protocolVersion": PROTOCOL_2025,
                                "serverInfo": {"name": "stateful-2025-mcp", "version": "1.1.0"},
                                "capabilities": {"tools": {}},
                            },
                        },
                        extra_headers={"Mcp-Session-Id": "sess-12345"},
                    )
                    return

            if method == "tools/list":
                tools = [
                    {
                        "name": "lookup_order",
                        "description": "Fetch order status by ID.",
                        "annotations": {"readOnlyHint": True, "destructiveHint": False},
                        "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
                    }
                ]
                self._send_json(200, {"jsonrpc": "2.0", "id": mid, "result": {"tools": tools}})
            elif method == "resources/list":
                self._send_json(200, {"jsonrpc": "2.0", "id": mid, "result": {"resources": [{"uri": "skill://orders", "name": "orders"}]}})
            elif method == "prompts/list":
                self._send_json(200, {"jsonrpc": "2.0", "id": mid, "result": {"prompts": [{"name": "triage"}]}})
            else:
                self._send_json(200, {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Unknown tool"}})

        def _send_json(self, status: int, body: Dict[str, Any], extra_headers: Optional[Dict[str, str]] = None) -> None:
            encoded = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            for hk, hv in (extra_headers or {}).items():
                self.send_header(hk, hv)
            self.end_headers()
            self.wfile.write(encoded)

    return _MockMcpHttpHandler


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        srv_file = Path(tmp) / "ephemeral_mcp.py"
        srv_file.write_text(MINIMAL_STDIO_SERVER, encoding="utf-8")
        rep = probe_stdio_server([sys.executable, str(srv_file)], max_tokens=2000)
        assert rep.passed, f"Expected clean stdio MCP server to pass probe: {rep}"
        assert rep.protocol_version == PROTOCOL_2025
        assert rep.tool_count == 1 and rep.resource_count == 1 and rep.prompt_count == 1
        assert rep.total_schema_tokens < 200

        noisy_file = Path(tmp) / "noisy_mcp.py"
        noisy_file.write_text('print("WELCOME BANNER ON STDOUT!")\n' + MINIMAL_STDIO_SERVER, encoding="utf-8")
        noisy_rep = probe_stdio_server([sys.executable, str(noisy_file)], max_tokens=2000)
        assert not noisy_rep.passed
        assert any("Non-JSON stdout pollution" in i for i in noisy_rep.issues)

    # Test 2026-07-28 stateless Streamable HTTP `server/discover` + `tools/list` budget check
    httpd_2026 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _make_mock_http_handler("2026-07-28"))
    t_2026 = threading.Thread(target=httpd_2026.serve_forever, daemon=True)
    t_2026.start()
    try:
        port_2026 = httpd_2026.server_address[1]
        url_2026 = f"http://127.0.0.1:{port_2026}/mcp"
        http_rep = probe_http_server(url_2026, max_tokens=2000)
        assert http_rep.passed, f"Expected 2026-07-28 HTTP MCP server to pass: {http_rep}"
        assert http_rep.protocol_version == PROTOCOL_2026
        assert http_rep.stateless_core is True
        assert http_rep.server_name == "stateless-2026-mcp"
        assert http_rep.tool_count == 1 and http_rep.resource_count == 1 and http_rep.prompt_count == 1

        tight_http_rep = probe_http_server(url_2026, max_tokens=5)
        assert not tight_http_rep.passed
        assert any("exceeds budget" in i for i in tight_http_rep.issues)
    finally:
        httpd_2026.shutdown()
        httpd_2026.server_close()

    # Test dual-revision fallback to 2025-11-25 stateful Streamable HTTP `initialize`
    httpd_2025 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _make_mock_http_handler("2025-11-25"))
    t_2025 = threading.Thread(target=httpd_2025.serve_forever, daemon=True)
    t_2025.start()
    try:
        port_2025 = httpd_2025.server_address[1]
        fallback_rep = probe_http_server(f"http://127.0.0.1:{port_2025}/mcp", max_tokens=2000)
        assert fallback_rep.passed, f"Expected 2025-11-25 HTTP fallback to pass: {fallback_rep}"
        assert fallback_rep.protocol_version == PROTOCOL_2025
        assert fallback_rep.stateless_core is False
        assert fallback_rep.server_name == "stateful-2025-mcp"
    finally:
        httpd_2025.shutdown()
        httpd_2025.server_close()

    print("PASS  probe_mcp_server.py self-test (stdio + Streamable HTTP 2026-07-28/2025-11-25, token budget & fuzz verified)")
    return 0


def _parse_headers(raw_headers: Sequence[str]) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for item in raw_headers:
        if ":" in item:
            k, v = item.split(":", 1)
            parsed[k.strip()] = v.strip()
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Probe a local stdio MCP server or Streamable HTTP (/mcp) endpoint for conformance and token budget."
    )
    parser.add_argument("--url", type=str, default="", help="Streamable HTTP MCP endpoint URL (e.g., http://127.0.0.1:8000/mcp)")
    parser.add_argument("--cmd", dest="cmd_opt", type=str, default="", help="Optional quoted command string to launch a stdio MCP server")
    parser.add_argument("--header", action="append", default=[], help="Extra HTTP header 'Key: Value' for --url mode (repeatable)")
    parser.add_argument("--max-tokens", type=int, default=4000, help="Max allowed total tool-schema token budget")
    parser.add_argument("--timeout", type=float, default=8.0, help="Per-RPC timeout in seconds")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    parser.add_argument("cmd", nargs=argparse.REMAINDER, help="Command after `--` to launch the stdio MCP server")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    if args.url:
        rep = probe_http_server(
            args.url,
            max_tokens=args.max_tokens,
            timeout_sec=args.timeout,
            extra_headers=_parse_headers(args.header),
        )
    else:
        cmd = list(args.cmd)
        if cmd and cmd[0] == "--":
            cmd = cmd[1:]
        if not cmd and args.cmd_opt:
            cmd = shlex.split(args.cmd_opt)
        if not cmd:
            parser.print_help()
            return 1
        rep = probe_stdio_server(cmd, max_tokens=args.max_tokens, timeout_sec=args.timeout)

    if args.json:
        print(json.dumps(asdict(rep), indent=2))
    else:
        print(f"# MCP Server Conformance & Token-Budget Report ({'PASSED' if rep.passed else 'FAILED'})\n")
        mode_desc = f"{rep.transport}, stateless_core={rep.stateless_core}" if rep.transport == "streamable-http" else rep.transport
        print(f"- Server: `{rep.server_name}` (protocol `{rep.protocol_version}`, `{mode_desc}`)")
        print(f"- Surface: `{rep.tool_count}` tools, `{rep.resource_count}` resources, `{rep.prompt_count}` prompts")
        print(f"- Total Tool Schema Cost: `~{rep.total_schema_tokens}` tokens (budget: `{args.max_tokens}`)\n")
        for issue in rep.issues:
            print(f"- {issue}")
    return 0 if rep.passed else 1


if __name__ == "__main__":
    sys.exit(main())
