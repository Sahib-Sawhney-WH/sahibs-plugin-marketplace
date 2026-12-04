# AGENTS.md - MCP Forge (`v1.1.0` - Production MCP Server, Security & Conformance Plugin)

This plugin equips AI coding agents to design, secure, optimize, package, and conformance-test production **Model Context Protocol (`MCP 2026-07-28` stateless core & `2025-11-25` / `2025-06-18` compatible)** servers across **Python (`mcp` SDK v2 `MCPServer` / standalone `fastmcp`), TypeScript (`@modelcontextprotocol/sdk`), C# (`ModelContextProtocol`), and Go (`go-sdk/mcp` & `mcp-go`)**.

While basic MCP tutorials cover simple tool registration, `mcp-forge` (`v1.1.0`) enforces `stdio` frame purity, Python SDK v2 import correctness (`MCP-SDK-001`), dual-revision `2026-07-28` (`server/discover`, `Mcp-Method`/`Mcp-Name`, `_meta` version declaration) + `2025-11-25` Streamable HTTP safety, OAuth 2.1 Resource Indicators (`RFC 9728` / `RFC 8707`), variable-tracked anti-confused-deputy rules, IP-pinned SSRF defense, tool-schema token budgets, and live `stdio` + HTTP conformance probing.

## Skill Routing Table

| Skill | When to Activate |
| :--- | :--- |
| [`skills/mcp-server-transports`](./skills/mcp-server-transports/SKILL.md) | Scaffolding `stdio` or Streamable HTTP (`/mcp`, `2026-07-28` + `2025-11-25`) MCP servers in Python (`MCPServer` / `fastmcp`), TypeScript, C#, or Go, or migrating away from deprecated `2024-11-05` `/sse` + `/messages` and SDK v1 `mcp.server.fastmcp`. |
| [`skills/mcp-tool-design-and-token-budgets`](./skills/mcp-tool-design-and-token-budgets/SKILL.md) | Designing workflow-oriented MCP tools, keeping total schema overhead `< 4,000` tokens, adding `ToolAnnotations`, cursor pagination, `MCPServerError` recovery, and progressive discovery. |
| [`skills/mcp-auth-and-security`](./skills/mcp-auth-and-security/SKILL.md) | Implementing OAuth 2.1 Resource Servers (`/.well-known/oauth-protected-resource` + `RFC 8707` audience checks + CIMD), blocking variable-mediated token passthrough, Origin/CORS guards, path containment, and IP-pinned SSRF defense. |
| [`skills/mcp-skills-prompts-and-resources`](./skills/mcp-skills-prompts-and-resources/SKILL.md) | Packaging Agent Skills (`agentskills.io`) alongside MCP `prompts/list`, `skill://` / `docs://` progressive-disclosure `resources/read` URIs, `.mcp.json`, and MCP Registry `server.json`. |
| [`skills/mcp-resilience-and-observability`](./skills/mcp-resilience-and-observability/SKILL.md) | Adding async connection pooling, timeouts, per-tenant token-bucket rate limits, `MCP_READ_ONLY` toggles, `stderr` JSON logging, and OpenTelemetry `gen_ai.tool.*` spans. |
| [`skills/mcp-conformance-and-fuzzing`](./skills/mcp-conformance-and-fuzzing/SKILL.md) | Running `probe_mcp_server.py` against live `stdio` (`-- <cmd>`) or Streamable HTTP (`--url <endpoint>`) MCP servers, plus C#/Go blueprints, in-memory unit tests, and tool-selection evals. |
| [`skills/mcp-review-and-validate`](./skills/mcp-review-and-validate/SKILL.md) | Auditing MCP server code and `.mcp.json` / `server.json` configs via `validate_mcp_server.py`. |
| [`skills/mcp-forge-shared`](./skills/mcp-forge-shared/SKILL.md) | Shared `MCP 2026-07-28` & `2025-11-25` protocol tables, version matrix (`2024-11-05` -> `2026-07-28`), SDK v2 API rules, and `MCP-*` validator catalog. Not directly user-invocable. |

## Non-Negotiable MCP Engineering Invariants

1. **Zero `stdout` Pollution on `stdio` (`MCP-PROTO-001`)**: Never call `print(...)`, `sys.stdout.write(...)`, `console.log(...)`, `Console.WriteLine(...)`, or `fmt.Println(...)` in a `stdio` MCP server. Route every log line to `stderr`.
2. **Streamable HTTP (`2026-07-28` + `2025-11-25`) & SDK v2 (`MCP-PROTO-002`, `MCP-SDK-001`)**: Target single-endpoint Streamable HTTP (`/mcp`) rather than legacy `/sse` + `/messages`, and never import retired `mcp.server.fastmcp` in Python (`use from mcp.server import MCPServer` or standalone `from fastmcp import FastMCP`).
3. **OAuth 2.1 Audience Binding & Zero Token Passthrough (`MCP-SEC-001`, `MCP-SEC-002`)**: Bind unauthenticated local HTTP servers to `127.0.0.1` + `Origin`/`Host` checks, forbid wildcard CORS with credentials, require OAuth 2.1 (`RFC 9728` + `RFC 8707` `aud` check) remotely, and NEVER forward incoming client `Authorization` tokens (inline or via local variables) to upstream APIs.
4. **Injection, Path & Anti-Rebinding SSRF Safety (`MCP-SEC-003`, `MCP-TOOL-002`)**: Enforce `Path.resolve().is_relative_to(ALLOWED_ROOT)`, forbid `shell=True` / `os.system` / `eval` / `exec` / `child_process.exec` / `new Function`, pin validated public IPs at the HTTP transport layer (`Host` + TLS `sni_hostname` + `follow_redirects=False`), and never block `async def` tools with sync I/O.
5. **Lean Schemas & Safety Annotations (`MCP-TOOL-001`, `MCP-CTX-001`, `MCP-CFG-001`)**: Declare `ToolAnnotations`, bound outputs with pagination, keep total server tool-schema cost `< 4,000` tokens, and never commit plaintext secrets in `.mcp.json` or `server.json`.
