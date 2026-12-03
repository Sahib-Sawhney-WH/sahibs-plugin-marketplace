---
name: mcp-review-and-validate
description: "Audit Python, TypeScript, C#, and Go MCP servers plus .mcp.json and server.json manifests for stdio corruption, OAuth 2.1 gaps, token passthrough, path/shell injection, and token bloat."
---

# MCP Server Security & Protocol Audit

Run `scripts/validate_mcp_server.py` across MCP server source code and `.mcp.json` / `claude_desktop_config.json` / `server.json` configurations.

## Reference
- **Complete `MCP-*` rule table**: [protocol-2025-and-rule-catalog.md](../mcp-forge-shared/references/protocol-2025-and-rule-catalog.md)

## Automated Audit Command
```bash
python skills/mcp-review-and-validate/scripts/validate_mcp_server.py <target-dir>
```
