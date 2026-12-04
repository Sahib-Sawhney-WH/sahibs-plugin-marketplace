---
description: "Migrate a legacy 2024-11-05 SSE (/sse + /messages) or Python SDK v1 MCP server to stateless 2026-07-28 & 2025-11-25 Streamable HTTP (/mcp)"
---

# `/mcp-forge:migrate-sse` - Migrate Legacy SSE & SDK v1 to Stateless Streamable HTTP

Upgrade deprecated `2024-11-05` split SSE (`/sse` + `/messages`) and Python `mcp` SDK v1 servers to modern `2026-07-28` + `2025-11-25` Streamable HTTP (`/mcp`).

## Execution Checklist
1. **Locate Legacy Transport & SDK v1 Surfaces (`MCP-PROTO-002`, `MCP-SDK-001`)**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" .` to locate `SseServerTransport`, split `/sse` + `/messages` routes, and retired `from mcp.server.fastmcp import FastMCP` imports.
2. **Upgrade Python / TypeScript Server Imports & Signatures**:
   - **Python**: Replace `from mcp.server.fastmcp import FastMCP` and `ToolError` with `from mcp.server import MCPServer, MCPServerError` (`ctx.mcp_server`), moving `host`, `port`, and `stateless_http=True` to `mcp.run(transport="streamable-http", host=..., port=..., stateless_http=True)` (or `mcp.streamable_http_app(stateless_http=True)`).
   - **TypeScript**: Replace `SseServerTransport` with `StreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableDnsRebindingProtection: true, allowedHosts: [...] })`.
3. **Unify Onto Single `/mcp` Endpoint With Dual-Revision Support**:
   - Serve `POST /mcp` accepting both `MCP-Protocol-Version: 2026-07-28` (`server/discover`, `Mcp-Method`/`Mcp-Name`, `_meta["io.modelcontextprotocol/protocolVersion"]`) and `2025-11-25` `initialize`.
   - Return `405 Method Not Allowed` (`Allow: POST`) on `GET /mcp` and `DELETE /mcp` when running statelessly behind horizontal load balancers.
4. **Harden Network & Auth Controls (`MCP-SEC-001`)**:
   - Enforce `Origin` and `Host` validation (or OAuth 2.1 `RFC 9728` + `RFC 8707` audience checks on non-loopback binds) and remove sticky-session ingress annotations.
5. **Verify Migration Live**:
   - Run `validate_mcp_server.py` and probe the upgraded endpoint with `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py" --url http://127.0.0.1:8000/mcp`.
