# MCP `2025-11-25` Protocol Matrix & `MCP-*` Validator Catalog

## 1. Transport & `2025-11-25` Feature Matrix

| Transport / Capability | Endpoint / Mechanism | Session / Lifecycle Model | Mandatory Guardrails |
| :--- | :--- | :--- | :--- |
| **`stdio`** | Process `stdin` / `stdout` | 1-to-1 child process | Zero non-JSON bytes on `stdout` (`stderr` for all logs); clean exit on `stdin` EOF |
| **Streamable HTTP (`2025-11-25`)** | Single `/mcp` (`POST`, `GET`, `DELETE`) | Stateless JSON (`405` on `GET`/`DELETE`) or `Mcp-Session-Id` + `MCP-Protocol-Version` header | Validate `Origin` & `Host`; bind `127.0.0.1` locally or require OAuth 2.1 (`RFC 9728` + `RFC 8707` + CIMD) remotely |
| **Async Tasks (`2025-11-25` `SEP-1686` - Experimental)** | `tasks/get`, `tasks/result`, `tasks/list`, `tasks/cancel` | States: `working`, `input_required`, `completed`, `failed`, `cancelled` | **Experimental**: Python `mcp` SDK deprecated `mcp.*.experimental` tasks for removal in `mcp 2.0` (shifting to formal MCP extensions). Prefer durable workflow / job-id polling tools in production; bound TTLs and isolate handles per caller if enabled |
| **Elicitation & Tool Sampling (`2025-11-25`)** | `elicitation/create` (`form` & `url` modes), `sampling/createMessage` (`tools` / `toolChoice`) | Client-mediated user input or sub-call | Use `url` mode (`SEP-1036`) for out-of-band sensitive auth/consent flows; never collect secrets in `form` mode |
| **Legacy HTTP+SSE (`2024-11-05`)** | Split `/sse` + `/messages` | Sticky connection | **Deprecated** - breaks horizontal stateless load balancers; migrate to Streamable HTTP `/mcp` |

## 2. `MCP-*` Validator Rule Catalog (`validate_mcp_server.py`)

| Code | Severity | Anti-Pattern Detected | Why It Breaks Production | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `MCP-PROTO-001` | `CRITICAL` | `print(...)` / `sys.stdout.write` / `console.log` / `Console.WriteLine` / `fmt.Println` in `stdio` server | Corrupts JSON-RPC 2.0 stream and disconnects Claude/Cursor immediately | Log exclusively to `sys.stderr` / `console.error` / `os.Stderr` |
| `MCP-PROTO-002` | `WARNING` | Legacy `SseServerTransport` or split `/sse` + `/messages` routes | Deprecated `2024-11-05` transport; fails behind stateless gateways | Migrate to Streamable HTTP (`streamable-http` / `StreamableHTTPServerTransport`) on `/mcp` |
| `MCP-SEC-001` | `CRITICAL` | HTTP MCP server binds `0.0.0.0` without OAuth 2.1 / JWT bearer verification | Exposes local/cluster tools to unauthenticated network callers (`Origin` alone does not protect `0.0.0.0`) | Bind `127.0.0.1` + validate `Origin`/`Host` locally, or enforce OAuth 2.1 bearer verification |
| `MCP-SEC-002` | `CRITICAL` | Incoming MCP client `Authorization` token forwarded to upstream API | Confused-deputy vulnerability forbidden by MCP Authorization spec | Validate token `aud` for this MCP server and use OBO or dedicated backend credentials |
| `MCP-SEC-003` | `CRITICAL` | `subprocess.*(..., shell=True)` or unvalidated `open(path)` / `Path(p).read_text()` in tool | Enables command injection or arbitrary host filesystem traversal | Pass argv lists (`shell=False`) and check `Path(p).resolve().is_relative_to(ROOT)` |
| `MCP-TOOL-001` | `WARNING` | `@mcp.tool` missing docstring/description or safety annotations | Host UI cannot distinguish safe read tools from destructive mutations | Add concise docstring + `annotations=ToolAnnotations(readOnlyHint=..., destructiveHint=...)` |
| `MCP-TOOL-002` | `CRITICAL` | Blocking `requests.*` or `time.sleep` inside `async def` tool | Freezes the entire async MCP server event loop across concurrent calls | Use `httpx.AsyncClient` / `asyncio.sleep` / `asyncio.to_thread` |
| `MCP-CTX-001` | `WARNING` | Tool schema description > 1,200 chars or unbounded list/dict dump | Bloats prompt token cost on every turn and overflows host context windows | Trim tool descriptions (`<= 350` tokens) and enforce `limit` + character truncation |
| `MCP-CFG-001` | `CRITICAL` | Hardcoded secret/token inside `.mcp.json`, `.vscode/mcp.json`, `claude_desktop_config.json`, or `server.json` | Leaks credentials when repo or desktop config is shared | Use `${ENV_VAR}` placeholders (`isSecret: true` in `server.json`) or OAuth 2.1 |
