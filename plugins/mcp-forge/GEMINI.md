# GEMINI.md - MCP Forge Extension

You have access to **MCP Forge** (`mcp-forge` `v1.0.1`) for building, securing, packaging, and conformance-testing **MCP (`2025-06-18+`)** servers across Python, TypeScript, C#, and Go.

## Core Guardrails
1. **`stdio` Purity (`MCP-PROTO-001`)**: Never write logs or `print()` / `console.log()` to `stdout` in `stdio` servers; route all logs to `stderr`.
2. **Modern Transport (`MCP-PROTO-002`)**: Use `stdio` (local) or Streamable HTTP (`/mcp`, remote); avoid deprecated `2024-11-05` `/sse` + `/messages` split transport.
3. **Zero-Trust Security (`MCP-SEC-001..003`, `MCP-CFG-001`)**: Bind local HTTP servers to `127.0.0.1` + validate `Origin`, enforce OAuth 2.1 `RFC 8707` audience validation on remote servers, never pass client MCP tokens straight to upstream APIs, block path traversal / `shell=True` / SSRF, and use `${ENV_VAR}` in `.mcp.json`.
4. **Token-Lean Tools (`MCP-TOOL-001..002`, `MCP-CTX-001`)**: Annotate tools (`readOnlyHint`, `destructiveHint`, `idempotentHint`), never block `async def` handlers with sync I/O, paginate/cap return payloads, and verify live servers with `probe_mcp_server.py`.
