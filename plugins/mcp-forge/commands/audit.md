---
description: "Run static security, protocol, async-hygiene, and .mcp.json secret checks across an MCP server repository"
---

# `/mcp-forge:audit` - Static MCP Security & Protocol Audit

Run `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" .` to detect `MCP-PROTO-001/002`, `MCP-SEC-001..003`, `MCP-TOOL-001/002`, `MCP-CTX-001`, and `MCP-CFG-001`, grouping fixes by `CRITICAL` and `WARNING`.
