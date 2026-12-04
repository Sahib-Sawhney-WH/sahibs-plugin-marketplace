---
name: mcp-conformance-and-fuzzing
description: "Probe live stdio and Streamable HTTP (/mcp, 2026-07-28 server/discover & 2025-11-25 initialize) MCP servers with probe_mcp_server.py to verify frame purity, schema token budgets, annotations, and fuzz resilience."
---

# Live MCP Server Conformance, Token-Budget & Fuzz Probe (`stdio` & Streamable HTTP)

Static code review catches structural bugs, while **`scripts/probe_mcp_server.py`** probes live MCP servers over **both** local `stdio` subprocess pipes and remote/local **Streamable HTTP (`/mcp`)** (`2026-07-28` stateless `server/discover` + `2025-11-25` stateful `initialize` fallback), measures exact context-window token cost, and fuzzes unknown tool calls.

## Reference
- **C# & Go server blueprints, per-tenant rate limiting, in-memory unit tests & tool-selection evals**: [polyglot-blueprints-testing-and-ratelimits.md](./references/polyglot-blueprints-testing-and-ratelimits.md)

## Run Against `stdio` or Streamable HTTP (`/mcp`) Servers

```bash
# 1. Probe a local Python stdio MCP server
python "${CLAUDE_SKILL_DIR}/scripts/probe_mcp_server.py" -- python my_mcp_server.py

# 2. Probe a Node/TypeScript stdio MCP server with strict token budget gate (max 4,000 tokens)
python "${CLAUDE_SKILL_DIR}/scripts/probe_mcp_server.py" --max-tokens 4000 -- node dist/index.js

# 3. Probe a live Streamable HTTP endpoint (negotiates 2026-07-28 server/discover -> 2025-11-25 fallback)
python "${CLAUDE_SKILL_DIR}/scripts/probe_mcp_server.py" --url http://127.0.0.1:8000/mcp --max-tokens 4000
```

## What `probe_mcp_server.py` Verifies
1. **Clean `stdio` Startup & Zero `stdout` Banner Pollution**: Fails immediately if a `stdio` server prints startup banners or logs onto `stdout` before or between JSON-RPC frames.
2. **Dual-Revision Handshake (`2026-07-28` & `2025-11-25`)**: Over `--url`, tests `MCP-Protocol-Version: 2026-07-28` + `Mcp-Method` + `_meta["io.modelcontextprotocol/protocolVersion"]` with `server/discover`, automatically falling back to `2025-11-25` `initialize` + `Mcp-Session-Id` on `UnsupportedProtocolVersionError` / HTTP 400. Over `stdio`, verifies `initialize` -> `notifications/initialized`.
3. **Catalog & Token-Cost Breakdown (`tools/list`, `resources/list`, `prompts/list`)**: Computes estimated token cost (`ceil(utf8_bytes / 4)`) per tool and across the entire server, flagging tools `> 400` tokens or servers exceeding `--max-tokens`.
4. **Annotation & Schema Hygiene**: Checks every tool for `description`, `inputSchema.type == "object"`, and `annotations` (`readOnlyHint` / `destructiveHint`).
5. **Negative / Fuzz Probe**: Sends an unknown tool call (`__mcp_forge_unknown_tool__` with `Mcp-Name` on `2026-07-28` HTTP) and verifies the server returns a clean JSON-RPC error or `isError: true` result without crashing.
