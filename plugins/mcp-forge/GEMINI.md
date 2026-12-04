# GEMINI.md - MCP Forge Extension

You have access to **MCP Forge** (`mcp-forge` `v1.1.0`) for building, securing, packaging, and conformance-testing **MCP (`2026-07-28` stateless core & `2025-11-25`)** servers across Python (`mcp` SDK v2 `MCPServer` / standalone `fastmcp`), TypeScript, C#, and Go.

## Core Guardrails
1. **`stdio` Purity & Modern Transport (`MCP-PROTO-001/002`)**: Never write `print()` or `console.log()` to `stdout` in `stdio` servers (route all logs to `stderr`); use `stdio` or Streamable HTTP (`/mcp`, supporting `2026-07-28` `server/discover` + `2025-11-25` `initialize`), never deprecated `/sse` + `/messages`.
2. **Python SDK v2 Imports (`MCP-SDK-001`)**: Never import removed `mcp.server.fastmcp` (`ModuleNotFoundError` in `mcp>=2.0`); use `from mcp.server import MCPServer` (`MCPServerError`, `ctx.mcp_server`), standalone `from fastmcp import FastMCP`, or low-level `Server("name", on_list_tools=..., on_call_tool=...)`.
3. **Zero-Trust Security (`MCP-SEC-001..003`, `MCP-CFG-001`)**: Bind local HTTP servers to `127.0.0.1` + validate `Origin`/`Host`, forbid wildcard CORS with credentials, enforce OAuth 2.1 `RFC 8707` audience checks on remote servers, never forward client MCP tokens (even via local variables) to upstream APIs, block command/code injection & path traversal, pin validated public IPs against DNS-rebinding SSRF, and use `${ENV_VAR}` in `.mcp.json`.
4. **Token-Lean Tools & Live Probing (`MCP-TOOL-001..002`, `MCP-CTX-001`)**: Annotate tools (`readOnlyHint`, `destructiveHint`, `idempotentHint`), never block `async def` handlers with sync I/O, bound outputs, and verify live servers via `probe_mcp_server.py` (`-- <cmd>` or `--url <http_endpoint>`).
