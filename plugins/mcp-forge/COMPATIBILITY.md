# MCP Forge Plugin Compatibility (`v1.1.0`)

Targets **Model Context Protocol `2026-07-28`** (stateless protocol core: per-request `_meta["io.modelcontextprotocol/protocolVersion"]`, `MCP-Protocol-Version: 2026-07-28`, `Mcp-Method` / `Mcp-Name` headers, cacheable `*/list`, `server/discover`, `UnsupportedProtocolVersionError`, and the Extensions Framework for MCP Apps & Tasks) while maintaining full **dual-revision compatibility with `2025-11-25` and `2025-06-18`** stateful `initialize` handshakes over `stdio` and Streamable HTTP (`/mcp`), plus **OAuth 2.1 (`RFC 9728`, `RFC 8707` & CIMD)**.

| Ecosystem | Recommended 2026 SDK | Avoid / Retired |
| :--- | :--- | :--- |
| **Python 3.10+** | Official `mcp>=2.0` (`from mcp.server import Context, MCPServer, MCPServerError`, `ctx.mcp_server`, or low-level `Server("name", on_list_tools=..., on_call_tool=...)`) OR standalone `fastmcp` (`from fastmcp import FastMCP`), `httpx` | Retired `from mcp.server.fastmcp import FastMCP` (`MCP-SDK-001`, `ModuleNotFoundError` in `mcp>=2.0`), `print()` on `stdio`, sync `requests.*` in `async def`, legacy `/sse` + `/messages` |
| **TypeScript / Node 20+** | `@modelcontextprotocol/sdk` (`McpServer`, `StreamableHTTPServerTransport`), `zod` | `console.log()` on `StdioServerTransport`, `SseServerTransport`, `child_process.exec`/`execSync`, wildcard CORS with credentials |
| **.NET 8 / 9 / 10** | `ModelContextProtocol` (`[McpServerToolType]`, `[McpServerTool]`) & `ModelContextProtocol.AspNetCore` | `Console.WriteLine` on `stdio`, unauthenticated `0.0.0.0` `MapMcp()` |
| **Go 1.22+** | `github.com/modelcontextprotocol/go-sdk/mcp` (`mcp.NewServer`, `mcp.AddTool`) / `github.com/mark3labs/mcp-go` | `fmt.Println` on `stdio`, unbounded tool outputs without pagination |
