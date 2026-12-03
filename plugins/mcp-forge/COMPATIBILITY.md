# MCP Forge Plugin Compatibility (`v1.0.0`)

Targets **Model Context Protocol `2025-06-18+`** (`stdio` & single-endpoint Streamable HTTP `/mcp`) and **OAuth 2.1 (`RFC 9728` & `RFC 8707`)** across Python, TypeScript, C#, and Go.

| Ecosystem | Recommended SDK | Avoid |
| :--- | :--- | :--- |
| **Python 3.10+** | `mcp>=1.9.0` (`FastMCP`, `ToolAnnotations`, `stateless_http=True`), `httpx` | `print()` on `stdio`, sync `requests.*` in `async def`, legacy `/sse` + `/messages` |
| **TypeScript / Node 20+** | `@modelcontextprotocol/sdk` (`McpServer`, `StreamableHTTPServerTransport`), `zod` | `console.log()` on `StdioServerTransport`, `SseServerTransport` |
| **.NET 8 / 9 / 10** | `ModelContextProtocol` & `ModelContextProtocol.AspNetCore` | Unauthenticated `0.0.0.0` listeners |
| **Go 1.22+** | `github.com/mark3labs/mcp-go` / `modelcontextprotocol/go-sdk` | Unbounded tool outputs without pagination |
