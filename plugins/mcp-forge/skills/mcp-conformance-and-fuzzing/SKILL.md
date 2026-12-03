---
name: mcp-conformance-and-fuzzing
description: "Spawn and probe local stdio MCP servers using probe_mcp_server.py to verify JSON-RPC initialize handshakes, stdout frame purity, exact tool-schema token budgets, annotations, and invalid-input resilience."
---

# Live MCP Server Conformance, Token-Budget & Fuzz Probe

Static code review catches structural bugs, while **`scripts/probe_mcp_server.py`** actually launches your MCP server subprocess over `stdio`, executes the JSON-RPC 2.0 handshake, measures exact context-window token cost, and fuzzes tool calls.

## Run Against Any `stdio` MCP Server

```bash
# Probe a Python MCP server
python skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py -- python my_mcp_server.py

# Probe a Node/TypeScript MCP server with strict token budget gate (max 4,000 tokens)
python skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py --max-tokens 4000 -- node dist/index.js
```

## What `probe_mcp_server.py` Verifies
1. **Clean Startup & Zero `stdout` Banner Pollution**: Fails immediately if the server prints startup banners or logs onto `stdout` before or between JSON-RPC frames.
2. **Protocol Handshake (`initialize` -> `notifications/initialized`)**: Verifies `protocolVersion`, `capabilities`, and `serverInfo`.
3. **Catalog & Token-Cost Breakdown (`tools/list`, `resources/list`, `prompts/list`)**: Computes estimated token cost (`ceil(utf8_bytes / 4)`) per tool and across the entire server, flagging tools `> 400` tokens or servers exceeding `--max-tokens`.
4. **Annotation & Schema Hygiene**: Checks every tool for `description`, `inputSchema.type == "object"`, and `annotations` (`readOnlyHint` / `destructiveHint`).
5. **Negative / Fuzz Probe**: Sends an unknown tool call (`__mcp_forge_nonexistent_probe__`) and verifies the server returns a clean JSON-RPC error or `isError: true` result **without** crashing or closing `stdout`.
