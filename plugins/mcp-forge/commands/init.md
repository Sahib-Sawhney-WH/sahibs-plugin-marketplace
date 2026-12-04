---
description: "Scaffold a production MCP 2026-07-28 & 2025-11-25 server (stdio or stateless Streamable HTTP /mcp) in Python (MCPServer), TypeScript, C#, or Go"
---

# `/mcp-forge:init` - Scaffold Production MCP Server

Scaffold a standards-compliant MCP server supporting both `2026-07-28` stateless HTTP and `2025-11-25` stateful handshakes using `mcp-server-transports`.

## Execution Checklist
1. **Choose Canonical Language SDK**:
   - **Python 3.10+**: Official `mcp` SDK v2 (`from mcp.server import Context, MCPServer, MCPServerError`), standalone `from fastmcp import FastMCP`, or low-level `Server("name", on_list_tools=..., on_call_tool=...)` - never retired `mcp.server.fastmcp` (`MCP-SDK-001`).
   - **TypeScript / Node 20+**: `@modelcontextprotocol/sdk` (`McpServer`, `StreamableHTTPServerTransport`, `StdioServerTransport`) + `zod`.
   - **C# (.NET 8/9/10) / Go 1.22+**: `ModelContextProtocol` `[McpServerToolType]` or `github.com/modelcontextprotocol/go-sdk/mcp` (`mcp.NewServer`).
2. **Configure Transport & `stderr`-Only Logging (`MCP-PROTO-001`)**:
   - Route all structured logs exclusively to `stderr` (`sys.stderr`, `console.error`, `os.Stderr`, `LogToStandardErrorThreshold = LogLevel.Trace`).
   - Support `MCP_TRANSPORT=stdio|streamable-http`; bind local HTTP to `127.0.0.1`, return `405` on stateless `GET`/`DELETE /mcp`, and validate `Origin`, `Host`, and `MCP-Protocol-Version` (`2026-07-28` & `2025-11-25`).
3. **Implement Annotated, Resilient Starter Tools**:
   - Add `ToolAnnotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`), `MCP_READ_ONLY=true` mutation gating, bounded `limit` pagination, and shared async HTTP client pooling.
4. **Generate Secret-Free `.mcp.json` (`MCP-CFG-001`)**:
   - Create `.mcp.json` using `${ENV_VAR}` placeholders only.
5. **Run Static & Live Verification**:
   - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" .` and `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py" -- <server_cmd>`.
