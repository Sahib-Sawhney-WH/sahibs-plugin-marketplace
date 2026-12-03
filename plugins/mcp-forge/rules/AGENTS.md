# Model Context Protocol (`2025-06-18+`) Production Engineering Rules

Follow these invariants whenever creating, editing, packaging, or reviewing MCP servers, `.mcp.json` manifests, or MCP-backed skills.

## 1. Transport & Protocol Correctness (`MCP-PROTO-001`, `MCP-PROTO-002`)
- **`stdio` Stream Purity**: In `stdio` MCP servers, `stdout` carries newline-delimited JSON-RPC 2.0 messages exclusively. Never call `print(...)`, `sys.stdout.write(...)`, or `console.log(...)`; configure all loggers to write to `sys.stderr` (`console.error` in Node).
- **Streamable HTTP (`2025-06-18+`)**: Use single-endpoint Streamable HTTP (`POST`/`GET`/`DELETE /mcp` with `Mcp-Session-Id` when stateful, or stateless JSON mode behind horizontal load balancers). Avoid legacy `2024-11-05` dual `/sse` + `/messages` endpoints on new servers.

## 2. Security, Auth & Sandboxing (`MCP-SEC-001..003`, `MCP-CFG-001`)
- **DNS Rebinding & Bind Address**: Local HTTP MCP servers without auth MUST bind `127.0.0.1` (never `0.0.0.0`) and validate the `Origin` header. Remote `0.0.0.0` servers MUST enforce authentication (OAuth 2.1 Resource Server exposing `/.well-known/oauth-protected-resource` per `RFC 9728` and validating token `aud` against the MCP server canonical URI per `RFC 8707`).
- **No Confused-Deputy Token Passthrough**: Never forward the incoming MCP `Authorization` bearer token directly to downstream third-party APIs; validate the token for your MCP server and acquire upstream tokens separately (e.g., OAuth 2.0 On-Behalf-Of or scoped backend credentials).
- **Input & Filesystem Hardening**: Canonicalize paths (`Path(p).resolve().is_relative_to(ALLOWED_ROOT)`), forbid `subprocess.*(..., shell=True)`, block SSRF to loopback/link-local/IMDS (`169.254.169.254`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), and support a `READ_ONLY=true` startup flag that disables mutating tools.
- **Secret-Free `.mcp.json`**: Never hardcode API keys, passwords, or bearer tokens inside `.mcp.json`, `claude_desktop_config.json`, or `server.json`; reference `${ENV_VAR}` placeholders.

## 3. Tool Design, Async Hygiene & Context Window Protection (`MCP-TOOL-001..002`, `MCP-CTX-001`)
- **Tool Annotations & Concise Schemas**: Provide `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint` annotations on tools so hosts gate destructive actions accurately. Keep individual tool descriptions crisp (`<= 350` tokens per tool; `< 4,000` tokens across the entire server) and offload bulky reference guides to `resources/read` (`skill://` or `docs://` URIs) or `prompts/list`.
- **Non-Blocking Async Execution**: Inside `async def` Python tool handlers, use `httpx.AsyncClient` / `aiofiles` / `asyncio.to_thread` - never block the event loop with `requests.*` or `time.sleep(...)`.
- **Bounded Responses & Structured Errors**: Always enforce `limit` / cursor pagination and character caps (`<= 16 KB` per tool response) and return actionable `isError: true` messages instead of raw stack traces.
