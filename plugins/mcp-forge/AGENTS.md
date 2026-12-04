# AGENTS.md - MCP Forge (Production MCP Server, Security & Conformance Plugin)

This plugin equips AI coding agents to design, secure, optimize, package, and conformance-test production **Model Context Protocol (**`MCP 2025-11-25`**, backward-compatible with `2025-06-18`)** servers across **Python (`mcp` / `FastMCP`), TypeScript (`@modelcontextprotocol/sdk`), C# (`ModelContextProtocol`), and Go (`mcp-go`)**.

While basic MCP tutorials cover simple tool registration, `mcp-forge` enforces protocol-breaking `stdio` purity, Streamable HTTP session/Origin safety, OAuth 2.1 Resource Indicators (`RFC 9728` / `RFC 8707`), anti-confused-deputy rules, tool-schema token budgets, Skills-over-MCP progressive disclosure, and live subprocess conformance probing.

## Skill Routing Table

| Skill | When to Activate |
| :--- | :--- |
| [`skills/mcp-server-transports`](./skills/mcp-server-transports/SKILL.md) | Scaffolding `stdio` or Streamable HTTP (`/mcp`, `2025-11-25`) MCP servers in Python, TypeScript, C#, or Go, or migrating away from deprecated `2024-11-05` `/sse` + `/messages` split endpoints. |
| [`skills/mcp-tool-design-and-token-budgets`](./skills/mcp-tool-design-and-token-budgets/SKILL.md) | Designing workflow-oriented MCP tools, keeping total schema overhead `< 4,000` tokens, adding `readOnlyHint`/`destructiveHint`/`idempotentHint`/`openWorldHint`, cursor pagination, `structuredContent`, and meta-tool discovery. |
| [`skills/mcp-auth-and-security`](./skills/mcp-auth-and-security/SKILL.md) | Implementing OAuth 2.1 Resource Servers (`/.well-known/oauth-protected-resource` + `RFC 8707` audience checks), preventing confused-deputy token passthrough, blocking DNS rebinding (`Origin` + `127.0.0.1`), path containment, and SSRF defense. |
| [`skills/mcp-skills-prompts-and-resources`](./skills/mcp-skills-prompts-and-resources/SKILL.md) | Packaging Agent Skills (`agentskills.io`) alongside MCP `prompts/list`, `skill://` / `docs://` progressive-disclosure `resources/read` URIs, `.mcp.json`, and MCP Registry `server.json` (`uvx`, `npx`, OCI containers). |
| [`skills/mcp-resilience-and-observability`](./skills/mcp-resilience-and-observability/SKILL.md) | Adding async connection pooling, timeouts, `ReadOnly` mode toggles, structured `isError: true` LLM recovery hints, `stderr` JSON logging, and OpenTelemetry `gen_ai.tool.*` spans. |
| [`skills/mcp-conformance-and-fuzzing`](./skills/mcp-conformance-and-fuzzing/SKILL.md) | Running `skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py` against a live MCP server to verify JSON-RPC `initialize`, `stdout` cleanliness, exact schema token cost, annotation coverage, and invalid-input resilience. |
| [`skills/mcp-review-and-validate`](./skills/mcp-review-and-validate/SKILL.md) | Auditing MCP server code and `.mcp.json` / `server.json` configs via `skills/mcp-review-and-validate/scripts/validate_mcp_server.py`. |
| [`skills/mcp-forge-shared`](./skills/mcp-forge-shared/SKILL.md) | Shared `MCP 2025-11-25` protocol tables and `MCP-*` validator rule catalog (`../mcp-forge-shared/...`). Not directly user-invocable. |

## Non-Negotiable MCP Engineering Invariants

1. **Zero `stdout` Pollution on `stdio` (`MCP-PROTO-001`)**: Never call `print(...)`, `sys.stdout.write(...)`, or `console.log(...)` in a `stdio` MCP server. Every log line MUST go to `sys.stderr` / `console.error`, or a single stray character will corrupt the JSON-RPC frame stream.
2. **Streamable HTTP Over Legacy SSE (`MCP-PROTO-002`)**: Target single-endpoint Streamable HTTP (`/mcp`) for remote/HTTP deployments; never scaffold deprecated `2024-11-05` dual `/sse` + `/messages` endpoints for new servers.
3. **OAuth 2.1 Audience Binding & Zero Token Passthrough (`MCP-SEC-001`, `MCP-SEC-002`)**: Bind unauthenticated local HTTP servers strictly to `127.0.0.1` with `Origin` validation; require OAuth 2.1 (`RFC 9728` + `RFC 8707` `aud` check) on `0.0.0.0`/remote servers, and NEVER forward the incoming MCP client token directly to upstream APIs (use OBO or separate backend credentials).
4. **Path/Shell/Async Safety (`MCP-SEC-003`, `MCP-TOOL-002`)**: Enforce `Path.resolve().is_relative_to(ALLOWED_ROOT)` on file paths, forbid `shell=True`, block private-IP SSRF (`169.254.169.254`, RFC1918), and never call blocking `requests.*` / `time.sleep` inside `async def` tools.
5. **Lean Schemas & Safety Annotations (`MCP-TOOL-001`, `MCP-CTX-001`, `MCP-CFG-001`)**: Declare `readOnlyHint`/`destructiveHint`/`idempotentHint` annotations, cap tool output sizes with pagination/truncation, keep total server tool-schema cost `< 4,000` tokens, and never commit plaintext secrets in `.mcp.json`.
