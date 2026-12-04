---
description: "Spawn and conformance-probe a local stdio MCP server for JSON-RPC handshake, stdout purity, schema token budget, annotations, and fuzz resilience"
---

# `/mcp-forge:probe` - Live MCP Conformance & Token-Budget Probe

Run `probe_mcp_server.py` against a local `stdio` MCP server command (`python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py" --max-tokens 4000 -- <command>`) and report `2025-11-25` protocol compliance, per-tool token costs, and fuzz resilience.
