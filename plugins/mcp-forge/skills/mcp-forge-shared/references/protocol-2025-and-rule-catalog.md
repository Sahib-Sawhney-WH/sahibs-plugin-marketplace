# MCP `2026-07-28` & `2025-11-25` Protocol Matrix & `MCP-*` Validator Catalog

See also [version-matrix-and-forbidden-apis.md](./version-matrix-and-forbidden-apis.md) for the full `2024-11-05` -> `2026-07-28` revision history and canonical SDK v2 API replacements.

## 1. Transport & Protocol Capability Matrix (`2026-07-28` + `2025-11-25`)

| Transport / Capability | Endpoint / Mechanism | Session / Lifecycle Model | Mandatory Guardrails |
| :--- | :--- | :--- | :--- |
| **`stdio`** | Process `stdin` / `stdout` | 1-to-1 child process (`2025-11-25` / `2026-07-28` `initialize`) | Zero non-JSON bytes on `stdout` (`stderr` for all logs); clean exit on `stdin` EOF |
| **Stateless Streamable HTTP (`2026-07-28`)** | Single `/mcp` (`POST`, `405` on `GET`/`DELETE`) | Per-request `_meta["io.modelcontextprotocol/protocolVersion"]` + `MCP-Protocol-Version: 2026-07-28`, `Mcp-Method` / `Mcp-Name`, `server/discover`, cacheable `*/list` | Validate `Origin` & `Host`; return `UnsupportedProtocolVersionError` on unknown versions; bind `127.0.0.1` locally or require OAuth 2.1 (`RFC 9728` + `RFC 8707` + CIMD) remotely |
| **Stateful Streamable HTTP (`2025-11-25`)** | Single `/mcp` (`POST`, `GET`, `DELETE`) | `initialize` -> `Mcp-Session-Id` + `MCP-Protocol-Version: 2025-11-25` | Keep enabled alongside `2026-07-28` for existing clients; cryptographically random `Mcp-Session-Id` bound to authenticated principal |
| **Extensions Framework (`2026-07-28`: MCP Apps & Tasks)** | Negotiated via `server/discover` / `capabilities.extensions` | Versioned extension namespaces (graduated from `2025-11-25` experimental `SEP-1686`) | Isolate task/app handles per authenticated tenant, enforce strict TTLs, and avoid removed Python SDK v1 `mcp.*.experimental` modules |
| **Elicitation & Tool Sampling (`2025-11-25`+)** | `elicitation/create` (`form` & `url` modes), `sampling/createMessage` (`tools` / `toolChoice`) | Client-mediated user input or sub-call | Use `url` mode (`SEP-1036`) for out-of-band sensitive auth/consent flows; never collect secrets in `form` mode |
| **Legacy HTTP+SSE (`2024-11-05`)** | Split `/sse` + `/messages` | Sticky connection | **Deprecated** - breaks horizontal stateless load balancers; migrate to Streamable HTTP `/mcp` |

## 2. `MCP-*` Validator Rule Catalog (`validate_mcp_server.py` v1.1.0)

| Code | Severity | Anti-Pattern Detected | Why It Breaks Production | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `MCP-PROTO-001` | `CRITICAL` | `print(...)` / `sys.stdout.write` / `console.log` / `Console.WriteLine` / `fmt.Println` in `stdio` server | Corrupts JSON-RPC 2.0 stream and disconnects Claude/Cursor immediately | Log exclusively to `sys.stderr` / `console.error` / `os.Stderr` |
| `MCP-PROTO-002` | `WARNING` | Legacy `SseServerTransport` or split `/sse` + `/messages` routes | Deprecated `2024-11-05` transport; fails behind stateless gateways | Migrate to Streamable HTTP (`streamable-http` / `StreamableHTTPServerTransport`) on `/mcp` |
| `MCP-SEC-001` | `CRITICAL` | HTTP MCP server binds `0.0.0.0` without OAuth 2.1 / JWT verification, or wildcard CORS (`*`) with `credentials: true` | Exposes MCP tools to unauthenticated network or cross-origin browser callers | Bind `127.0.0.1` + validate `Origin`/`Host` locally, restrict CORS origins, or enforce OAuth 2.1 `RFC 8707` bearer verification |
| `MCP-SEC-002` | `CRITICAL` | Incoming MCP client `Authorization` token forwarded (inline or via local variable) to upstream API | Confused-deputy vulnerability forbidden by MCP Authorization spec | Validate token `aud` for this MCP server and acquire upstream tokens via OBO (`RFC 8693`) or Workload Identity |
| `MCP-SEC-003` | `CRITICAL` | `shell=True`, `os.system`, `os.popen`, `eval`, `exec`, `create_subprocess_shell`, TS `child_process.exec`/`execSync`, `new Function`, or unguarded `open(param)` / `Path(p).read_text()` | Enables remote command/code injection or arbitrary host filesystem traversal | Use argv lists (`shell=False` / `execFile`), remove `eval`/`exec`, and check `Path(p).resolve().is_relative_to(ROOT)` |
| `MCP-SDK-001` | `WARNING` | Retired Python `mcp` SDK v1 `mcp.server.fastmcp` import | `mcp>=2.0` removed `mcp.server.fastmcp`, raising `ModuleNotFoundError` at startup | Use `from mcp.server import MCPServer` (`MCPServerError`, `ctx.mcp_server`) in SDK v2, or `from fastmcp import FastMCP` (`pip install fastmcp`) |
| `MCP-TOOL-001` | `WARNING` | `@mcp.tool` missing docstring/description or safety annotations | Host UI cannot distinguish safe read tools from destructive mutations | Add concise docstring + `annotations=ToolAnnotations(readOnlyHint=..., destructiveHint=...)` |
| `MCP-TOOL-002` | `CRITICAL` | Blocking `requests.*`, `urllib.request.urlopen`, or `time.sleep` inside `async def` tool | Freezes the entire async MCP server event loop across concurrent calls | Use `httpx.AsyncClient` / `asyncio.sleep` / `asyncio.to_thread` |
| `MCP-CTX-001` | `WARNING` | Tool schema description > 1,200 chars or unbounded list/dict dump | Bloats prompt token cost on every turn and overflows host context windows | Trim tool descriptions (`<= 350` tokens) and enforce `limit` + character truncation |
| `MCP-CFG-001` | `CRITICAL` | Hardcoded secret/token inside `.mcp.json`, `.vscode/mcp.json`, `claude_desktop_config.json`, or `server.json` | Leaks credentials when repo or desktop config is shared | Use `${ENV_VAR}` placeholders (`isSecret: true` in `server.json`) or OAuth 2.1 |
