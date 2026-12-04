# Contributing to MCP Forge (`v1.1.0`)

## Required Pre-PR Checks

Run from `plugins/mcp-forge/`:

```bash
node scripts/validate-plugin.mjs
python skills/mcp-review-and-validate/scripts/validate_mcp_server.py --self-test
python skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py --self-test
python -m pytest tests
```
