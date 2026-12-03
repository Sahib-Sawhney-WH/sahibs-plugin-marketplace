---
description: "Spawn and conformance-probe a local stdio MCP server for JSON-RPC handshake, stdout purity, schema token budget, annotations, and fuzz resilience"
---

# `/mcp-forge:probe` - Live MCP Conformance & Token-Budget Probe

Run `skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py` against a local `stdio` MCP server command (`python skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py --max-tokens 4000 -- <command>`) and report protocol compliance, per-tool token costs, and fuzz resilience.
