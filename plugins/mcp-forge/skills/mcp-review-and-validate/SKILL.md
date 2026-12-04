---
name: mcp-review-and-validate
description: "Audit Python, TypeScript, C#, and Go MCP servers plus .mcp.json and server.json manifests for stdio corruption, retired SDK v1 imports, OAuth/CORS gaps, variable token passthrough, command/path injection, and token bloat."
---

# MCP Server Security, SDK v2 & Protocol Audit

Run `scripts/validate_mcp_server.py` across MCP server source code and `.mcp.json` / `claude_desktop_config.json` / `server.json` configurations to catch protocol-breaking, security-critical, and retired SDK v1 bugs with zero false positives.

## References
- **Complete `MCP-*` rule table (`MCP-PROTO`, `MCP-SEC`, `MCP-SDK`, `MCP-TOOL`, `MCP-CTX`, `MCP-CFG`)**: [protocol-2025-and-rule-catalog.md](../mcp-forge-shared/references/protocol-2025-and-rule-catalog.md)
- **Protocol version floors (`2024-11-05` -> `2026-07-28`) & SDK v2 replacements**: [version-matrix-and-forbidden-apis.md](../mcp-forge-shared/references/version-matrix-and-forbidden-apis.md)

## Automated Audit Commands
```bash
# Human-readable audit report
python "${CLAUDE_SKILL_DIR}/scripts/validate_mcp_server.py" <target-dir>

# Machine-readable JSON report (used by hooks/post-edit-guardrail.mjs)
python "${CLAUDE_SKILL_DIR}/scripts/validate_mcp_server.py" <target-dir> --json
```
