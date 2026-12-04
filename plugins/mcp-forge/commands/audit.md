---
description: "Run static security, protocol, Python SDK v2 import, async-hygiene, and .mcp.json secret checks across an MCP server repository"
---

# `/mcp-forge:audit` - Static MCP Security, SDK v2 & Protocol Audit

Execute a comprehensive static security and protocol compliance audit across MCP server source code and configuration manifests.

## Execution Checklist
1. **Run Static Analyzer**:
   - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" . --json` (or target path `$ARGUMENTS`).
2. **Triage `CRITICAL` Blockers First**:
   - `MCP-PROTO-001`: Remove `print()` / `sys.stdout.write()` / `console.log()` / `Console.WriteLine()` / `fmt.Println()` on `stdio` servers; direct logs to `stderr`.
   - `MCP-SEC-001`: Replace unauthenticated `0.0.0.0` binds with `127.0.0.1` + `Origin`/`Host` validation or OAuth 2.1 `RFC 8707` audience verification, and eliminate wildcard CORS (`*`) with `credentials: true`.
   - `MCP-SEC-002`: Stop forwarding incoming MCP `Authorization` tokens (inline or via local variables) to downstream APIs; use OBO (`RFC 8693`) or Workload Identity.
   - `MCP-SEC-003`: Replace `shell=True`, `os.system`, `os.popen`, `eval`, `exec`, `create_subprocess_shell`, `child_process.exec`/`execSync`, and `new Function` with safe argv APIs, and enforce `resolve().is_relative_to(ROOT)` path containment.
   - `MCP-TOOL-002`: Replace blocking `requests.*` or `time.sleep` inside `async def` tools with `httpx.AsyncClient` / `asyncio.sleep`.
   - `MCP-CFG-001`: Replace plaintext credentials in `.mcp.json`, `.vscode/mcp.json`, or `server.json` with `${ENV_VAR}` placeholders.
3. **Resolve `WARNING` Upgrades**:
   - `MCP-SDK-001`: Migrate retired `mcp.server.fastmcp` imports to `from mcp.server import MCPServer` (SDK v2) or standalone `from fastmcp import FastMCP`.
   - `MCP-PROTO-002`, `MCP-TOOL-001`, `MCP-CTX-001`: Migrate legacy SSE to Streamable HTTP (`/mcp`), add `ToolAnnotations`, and trim descriptions > 1,200 chars.
4. **Re-Verify Clean Pass**:
   - Re-run `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" .` until exit code `0` with zero findings.
