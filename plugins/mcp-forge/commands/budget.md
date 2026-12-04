---
description: "Audit and shrink bloated MCP tool schemas (<4,000 total tokens) using workflow consolidation, progressive discovery, and skill:// resources"
---

# `/mcp-forge:budget` - Optimize MCP Context-Window Token Budget

Measure and reduce `tools/list` JSON Schema token consumption using `mcp-tool-design-and-token-budgets` and `mcp-skills-prompts-and-resources`.

## Execution Checklist
1. **Capture Exact Baseline Token Footprint**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py" --json -- <server_cmd>` (or `--url <http_endpoint>`) and record per-tool tokens and `total_schema_tokens`.
2. **Consolidate Fragmented 1:1 CRUD Tools**:
   - Merge fine-grained REST wrapper tools (e.g., `get_ticket`, `get_ticket_comments`, `get_ticket_Watchers`) into coarse, high-leverage workflow tools with optional `include` filters.
3. **Trim Verbose Descriptions & Parameter Schemas (`MCP-CTX-001`)**:
   - Keep each tool schema `<= 250-350` tokens (`< 4,000` tokens across the entire server).
   - Move multi-paragraph query syntax, examples, and troubleshooting guides out of tool docstrings into on-demand `@mcp.resource("skill://{topic}")` or `docs://` resources.
4. **Apply Progressive Discovery for Large Catalogs (40+ Endpoints)**:
   - Replace dozens of rarely used tools with `search_catalog`, `describe_operation`, and `execute_operation` backed by `resources/read`.
5. **Bound Tool Return Payloads**:
   - Add `limit` (`<= 100`), `cursor` pagination, and response byte caps (`<= 16 KB`) so tool execution outputs do not flood the conversation history.
6. **Re-Measure & Confirm Savings**:
   - Re-run `probe_mcp_server.py` and `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" .` and report the exact token reduction.
