---
description: "Probe a live stdio or Streamable HTTP (/mcp, 2026-07-28 & 2025-11-25) MCP server for conformance, stdout purity, token budget, annotations, and fuzz resilience"
---

# `/mcp-forge:probe` - Live MCP `stdio` & Streamable HTTP Conformance Probe

Run `probe_mcp_server.py` from `mcp-conformance-and-fuzzing` against a live `stdio` subprocess or Streamable HTTP (`/mcp`) endpoint.

## Execution Checklist
1. **Select Target Transport Mode**:
   - **Local `stdio` subprocess**:
     `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py" --max-tokens 4000 -- <command_and_args>`
   - **Live Streamable HTTP endpoint (`2026-07-28` + `2025-11-25`)**:
     `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py" --url <http_endpoint> --max-tokens 4000`
2. **Inspect Protocol Negotiation & Frame Purity**:
   - On `stdio`, confirm zero pre-handshake or mid-stream `stdout` text pollution and valid `initialize` -> `notifications/initialized`.
   - On `--url`, confirm `MCP-Protocol-Version: 2026-07-28` + `Mcp-Method` + `_meta["io.modelcontextprotocol/protocolVersion"]` `server/discover` (or clean `2025-11-25` stateful `initialize` fallback).
3. **Evaluate Schema Hygiene & Token Budget**:
   - Verify every tool defines a concise `description`, `inputSchema.type == "object"`, and `annotations` (`readOnlyHint` / `destructiveHint`).
   - Flag individual tools > `400` tokens and block total `tools/list` footprints exceeding `--max-tokens` (`4,000` default).
4. **Verify Negative / Fuzz Resilience**:
   - Confirm `__mcp_forge_unknown_tool__` returns a structured JSON-RPC `error` or `result.isError = true` without crashing or hanging.
5. **Report Scorecard & Fixes**:
   - Summarize protocol version, transport mode, tool/resource/prompt counts, token total, and prioritized fixes.
