# MCP Protocol Version Matrix (`2024-11-05` -> `2026-07-28`) & Forbidden vs Canonical SDK APIs

## 1. MCP Specification Revision Timeline & Feature Floors

| Spec Revision | Status | Transport & Session Core | Key Capabilities Introduced / Changed |
| :--- | :--- | :--- | :--- |
| **`2024-11-05`** | Legacy / Deprecated | `stdio` + split HTTP+SSE (`GET /sse` + `POST /messages`, sticky session required) | Initial tools, resources, prompts, roots, and sampling. Split SSE endpoints break stateless load balancers. |
| **`2025-03-26`** | Superseded | Single-endpoint Streamable HTTP (`/mcp`) introduced | `ToolAnnotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`), `audio` content, initial OAuth 2.1 flow, temporary JSON-RPC batching. |
| **`2025-06-18`** | Compatible Baseline | Streamable HTTP (`/mcp`) + `MCP-Protocol-Version` header required post-init | Removed JSON-RPC batching; added `structuredContent` + `outputSchema`, form-mode `elicitation/create`, OAuth 2.1 Protected Resource Metadata (`RFC 9728`) + mandatory `RFC 8707` Resource Indicators (`aud`), `_meta` field rules. |
| **`2025-11-25`** | Stateful Baseline (`stdio` & existing clients) | `stdio` + stateful/stateless Streamable HTTP (`initialize` -> `notifications/initialized`) | OAuth Client ID Metadata Documents (CIMD), URL-mode elicitation (`SEP-1036`), `WWW-Authenticate` `insufficient_scope` step-up consent, tool-enabled `sampling/createMessage` (`tools` + `toolChoice`), icons, and experimental Tasks (`SEP-1686`). |
| **`2026-07-28`** | **Current (Finalized July 28, 2026)** | **Stateless Protocol Core** on HTTP + `stdio` parity | Per-request version declaration via `_meta["io.modelcontextprotocol/protocolVersion"]` + `MCP-Protocol-Version: 2026-07-28`; `Mcp-Method` & `Mcp-Name` HTTP transport headers; cacheable `*/list` operations; `server/discover` capability discovery; `UnsupportedProtocolVersionError`; formal **Extensions Framework** graduating **MCP Apps** & **MCP Tasks**. |

---

## 2. Dual-Revision Negotiation Strategy (`2026-07-28` + `2025-11-25`)

Production MCP servers in 2026 must interoperate cleanly across both **stateless `2026-07-28` HTTP gateways/clients** and **stateful `2025-11-25` `stdio`/IDE clients**:

1. **Stateless `2026-07-28` HTTP Path**:
   - Accept requests carrying `MCP-Protocol-Version: 2026-07-28` and `params._meta["io.modelcontextprotocol/protocolVersion"] == "2026-07-28"` without requiring a prior sticky `initialize` session or `Mcp-Session-Id`.
   - Expose `server/discover` returning `protocolVersion`, `serverInfo`, `capabilities`, and negotiated `extensions` (such as MCP Apps and MCP Tasks).
   - Honor `Mcp-Method` (e.g., `tools/call`, `tools/list`) and `Mcp-Name` (tool, prompt, or resource identifier) headers for edge gateway routing, WAF policies, and per-tool rate limits, and allow deterministic caching on `tools/list`, `resources/list`, and `prompts/list` when `listChanged` is static.
2. **Stateful `2025-11-25` Compatibility Path**:
   - Continue supporting `initialize` -> `notifications/initialized` handshakes over `stdio` and Streamable HTTP (`Mcp-Session-Id` when stateful, or `sessionIdGenerator: undefined` / `stateless_http=True`).
   - When an incoming request declares an unknown protocol revision, return `UnsupportedProtocolVersionError` (or HTTP `400 Bad Request` on invalid `MCP-Protocol-Version` headers) listing supported revisions `["2026-07-28", "2025-11-25"]` so clients negotiate cleanly.

---

## 3. Forbidden vs Canonical SDK APIs Across Python, TypeScript, C#, and Go

### Python (`mcp>=2.0` Official SDK vs Standalone `fastmcp`)

| Forbidden / Retired Pattern | Why It Fails | Canonical 2026 Replacement |
| :--- | :--- | :--- |
| `from mcp.server.fastmcp import FastMCP` (`MCP-SDK-001`) | **Removed in `mcp` SDK v2** (`ModuleNotFoundError: No module named 'mcp.server.fastmcp'`) | Official SDK v2: `from mcp.server import MCPServer` (`mcp = MCPServer("Demo")`), OR standalone PyPI package: `from fastmcp import FastMCP` (`pip install fastmcp`) |
| `from mcp.server.fastmcp.exceptions import ToolError` | Removed alongside `mcp.server.fastmcp` in `mcp` v2 | Official SDK v2: `from mcp.server import MCPServerError` (or `from mcp.server.mcpserver import MCPServerError`), OR return `CallToolResult(..., isError=True)` |
| `ctx.fastmcp` on `Context` | Renamed on official `mcp` v2 `Context` | `ctx.mcp_server` (from `from mcp.server import Context, MCPServer`) |
| `@server.list_tools()` decorator on bare `Server("name")` | Low-level `mcp` v2 `Server` shifted to constructor callbacks | `Server("orders-mcp", on_list_tools=list_tools_fn, on_call_tool=call_tool_fn)` |
| `mcp.server.experimental` task helpers | Removed in `mcp` v2 in favor of the `2026-07-28` Extensions Framework | Formal MCP Tasks extension or durable job-id polling tools |
| `SseServerTransport` (`/sse` + `/messages`) (`MCP-PROTO-002`) | Deprecated `2024-11-05` sticky transport | `mcp.run(transport="streamable-http", host="127.0.0.1", port=8000, stateless_http=True)` or `mcp.streamable_http_app(stateless_http=True)` |

### TypeScript (`@modelcontextprotocol/sdk`)

| Forbidden / Legacy Pattern | Why It Fails | Canonical 2026 Replacement |
| :--- | :--- | :--- |
| `SseServerTransport` (`@modelcontextprotocol/sdk/server/sse.js`) | Deprecated `2024-11-05` split SSE transport (`MCP-PROTO-002`) | `StreamableHTTPServerTransport` (`sessionIdGenerator: undefined` for stateless, `enableDnsRebindingProtection: true`) |
| `console.log(...)` with `StdioServerTransport` (`MCP-PROTO-001`) | Writes non-JSON text to `stdout`, corrupting JSON-RPC frames | `console.error(...)` or a structured `pino`/`winston` logger writing to `process.stderr` (`fd 2`) |
| `child_process.exec(...)` / `execSync(...)`, `eval(...)`, `new Function(...)` (`MCP-SEC-003`) | Shell metacharacter and code injection from tool arguments | `execFile` / `spawn` with fixed argument arrays (`shell: false`) and `zod` input validation |
| `cors({ origin: "*", credentials: true })` (`MCP-SEC-001`) | Cross-origin credential exposure | Explicit `ALLOWED_ORIGINS` allowlist + strict `Origin` and `Host` header validation |

### C# (`ModelContextProtocol` & `ModelContextProtocol.AspNetCore`)

| Forbidden / Unsafe Pattern | Why It Fails | Canonical 2026 Replacement |
| :--- | :--- | :--- |
| `Console.WriteLine(...)` with `WithStdioServerTransport()` (`MCP-PROTO-001`) | Corrupts `stdio` JSON-RPC frames | `builder.Logging.AddConsole(o => o.LogToStandardErrorThreshold = LogLevel.Trace)` + `ILogger<T>` |
| Unauthenticated `app.MapMcp("/mcp")` on `0.0.0.0` (`MCP-SEC-001`) | Exposes registered `[McpServerTool]` methods to network callers | `app.MapMcp("/mcp").RequireAuthorization("McpOAuth21ResourcePolicy")` validating JWT `aud` (`RFC 8707`) |
| Sync `.Result` / `.GetAwaiter().GetResult()` inside tool methods | Thread-pool starvation under concurrent tool calls | `async Task<CallToolResult>` / `async Task<string>` accepting `CancellationToken` |

### Go (`github.com/modelcontextprotocol/go-sdk/mcp` & `github.com/mark3labs/mcp-go`)

| Forbidden / Unsafe Pattern | Why It Fails | Canonical 2026 Replacement |
| :--- | :--- | :--- |
| `fmt.Println(...)` / `fmt.Printf(...)` on `stdio` (`MCP-PROTO-001`) | Corrupts `stdio` JSON-RPC stream | `slog.New(slog.NewJSONHandler(os.Stderr, nil))` |
| `exec.CommandContext(ctx, "sh", "-c", arg)` | Shell command injection | `exec.CommandContext(ctx, binary, validatedArgs...)` without a shell |
| Unbounded slice serialization in tool return | Overflows client context window (`MCP-CTX-001`) | Enforce `limit` (`<= 100`), cursor pagination, and byte-length truncation |
