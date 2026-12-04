# Model Context Protocol (`2026-07-28` & `2025-11-25`) Production Engineering Rules

Follow these invariants whenever creating, editing, packaging, or reviewing MCP servers, `.mcp.json` manifests, or MCP-backed skills.

## 1. Transport, Dual-Revision Protocol & SDK v2 Correctness (`MCP-PROTO-001/002`, `MCP-SDK-001`)
- **`stdio` Stream Purity**: In `stdio` MCP servers, `stdout` carries newline-delimited JSON-RPC 2.0 messages exclusively. Never call `print(...)`, `sys.stdout.write(...)`, `console.log(...)`, `Console.WriteLine(...)`, or `fmt.Println(...)`; configure all loggers to write to `stderr`.
- **Streamable HTTP (`2026-07-28` + `2025-11-25`)**: Use single-endpoint Streamable HTTP (`/mcp`) supporting stateless `2026-07-28` (`MCP-Protocol-Version: 2026-07-28`, `_meta["io.modelcontextprotocol/protocolVersion"]`, `Mcp-Method`/`Mcp-Name`, cacheable `*/list`, `server/discover`) alongside `2025-11-25` stateful `initialize` handshakes. Avoid legacy `2024-11-05` `/sse` + `/messages` split endpoints.
- **Python `mcp` SDK v2 Imports**: Official Python `mcp>=2.0` removed `mcp.server.fastmcp` (`ModuleNotFoundError`). Always use `from mcp.server import Context, MCPServer, MCPServerError` (`ctx.mcp_server`), standalone `from fastmcp import FastMCP`, or low-level `Server("name", on_list_tools=..., on_call_tool=...)`.

## 2. Security, Auth & Sandboxing (`MCP-SEC-001..003`, `MCP-CFG-001`)
- **Bind Address, Origin & CORS**: Local HTTP MCP servers without auth MUST bind `127.0.0.1`, validate `Origin` and `Host`, and never pair wildcard CORS (`*`) with `credentials: true`. Remote `0.0.0.0` servers MUST act as OAuth 2.1 Resource Servers (`/.well-known/oauth-protected-resource` per `RFC 9728`, exact `aud` validation per `RFC 8707`, and CIMD).
- **No Confused-Deputy Token Passthrough**: Never forward the incoming MCP `Authorization` bearer token (either inline or via local variables) to downstream APIs; use OAuth 2.0 On-Behalf-Of (`RFC 8693`) or scoped Workload Identity.
- **Injection, Filesystem & Anti-Rebinding SSRF Hardening**: Canonicalize paths (`Path(p).resolve().is_relative_to(ALLOWED_ROOT)`), forbid `shell=True` / `os.system` / `eval` / `exec` / `create_subprocess_shell` / TS `child_process.exec` / `new Function`, pin validated public IPs at the HTTP transport layer (`Host` + TLS `sni_hostname` + `follow_redirects=False`) so `TTL=0` DNS rebinding cannot reach `169.254.169.254` or `127.0.0.1`, and support `MCP_READ_ONLY=true`.
- **Secret-Free `.mcp.json`**: Never hardcode API keys, passwords, or bearer tokens inside `.mcp.json`, `claude_desktop_config.json`, or `server.json`; reference `${ENV_VAR}` placeholders.

## 3. Tool Design, Async Hygiene & Context Window Protection (`MCP-TOOL-001..002`, `MCP-CTX-001`)
- **Tool Annotations & Concise Schemas**: Declare `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint` on tools. Keep tool schemas `<= 350` tokens (`< 4,000` tokens across the server) and offload reference playbooks to `skill://` or `docs://` MCP resources.
- **Non-Blocking Async & Rate Limits**: Inside `async def` Python handlers, use `httpx.AsyncClient` / `asyncio.sleep` / `asyncio.to_thread` (never `requests.*` or `time.sleep`), enforce per-tenant token-bucket rate limits, paginate/cap return payloads (`<= 16 KB`), and return actionable `MCPServerError` / `isError: true` recovery hints.
