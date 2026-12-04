# CLAUDE.md - MCP Forge Plugin (`v1.1.0`)

See [`AGENTS.md`](./AGENTS.md) for the skill routing table and [`rules/AGENTS.md`](./rules/AGENTS.md) for MCP `2026-07-28` & `2025-11-25` protocol, Python SDK v2 (`MCPServer`), security, and token-budget invariants.

## Plugin Verification

```bash
node scripts/validate-plugin.mjs
python skills/mcp-review-and-validate/scripts/validate_mcp_server.py --self-test
python skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py --self-test
python -m pytest tests
```
