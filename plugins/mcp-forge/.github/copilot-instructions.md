# GitHub Copilot Instructions - MCP Forge

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md) when building or reviewing MCP servers and `.mcp.json` configs:
- Route all `stdio` server logs to `stderr` (zero `print()` / `console.log()`), prefer Streamable HTTP (`/mcp`) over legacy SSE, enforce `127.0.0.1` + `Origin` or OAuth 2.1 `RFC 8707` audience checks, forbid client-token passthrough, annotate tools (`readOnlyHint`/`destructiveHint`), keep schemas `< 4,000` tokens, and cap returned payload sizes.
