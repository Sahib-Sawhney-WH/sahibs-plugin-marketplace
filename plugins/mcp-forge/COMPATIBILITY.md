# MCP Forge Plugin Compatibility (`v1.0.2`)

Targets **Model Context Protocol `2025-11-25`** (backward-compatible with `2025-06-18`; `stdio` & single-endpoint Streamable HTTP `/mcp`, URL Elicitation, and *experimental* `SEP-1686` Tasks - note that the Python `mcp` SDK deprecated its `mcp.*.experimental` task helpers ahead of removal in `mcp 2.0` in favor of formal MCP extensions) and **OAuth 2.1 (`RFC 9728`, `RFC 8707` & CIMD)** across Python, TypeScript, C#, and Go.

| Ecosystem | Recommended SDK | Avoid |
| :--- | :--- | :--- |
| **Python 3.10+** | `mcp>=1.9.0` (`FastMCP(..., host=, port=, stateless_http=True)`, `ToolAnnotations`, `ToolError`; or `mcp>=2.0` `MCPServer`), `httpx` | `print()` on `stdio`, passing `host`/`port` to v1 `FastMCP.run()`, sync `requests.*` in `async def`, legacy `/sse` + `/messages` |
| **TypeScript / Node 20+** | `@modelcontextprotocol/sdk` (`McpServer`, `StreamableHTTPServerTransport`), `zod` | `console.log()` on `StdioServerTransport`, `SseServerTransport` |
| **.NET 8 / 9 / 10** | `ModelContextProtocol` & `ModelContextProtocol.AspNetCore` | Unauthenticated `0.0.0.0` listeners |
| **Go 1.22+** | `github.com/mark3labs/mcp-go` / `modelcontextprotocol/go-sdk` | Unbounded tool outputs without pagination |
