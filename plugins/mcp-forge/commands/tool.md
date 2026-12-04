---
description: "Design workflow-oriented MCP tools with ToolAnnotations, bounded schemas (<350 tokens/tool), cursor pagination, and SDK v2 MCPServerError recovery"
---

# `/mcp-forge:tool` - Design Token-Lean, Annotated MCP Tools

Design or refactor MCP tools for high first-turn selection accuracy and minimal context-window cost using `mcp-tool-design-and-token-budgets`.

## Execution Checklist
1. **Model Coarse User Workflows, Not Raw CRUD**:
   - Combine related read calls into cohesive domain tools with typed Pydantic / `zod` / JSON Schema parameters and constrained enums (`<= 350` tokens per tool schema).
2. **Attach Mandatory `ToolAnnotations` (`MCP-TOOL-001`)**:
   - Set `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint` accurately on every tool so hosts auto-approve safe queries and gate destructive mutations.
3. **Enforce Pagination & Output Caps (`MCP-CTX-001`)**:
   - Require `limit` (`default=25`, `le=100`) and `cursor` on list/search tools, returning `next_cursor` and `truncated` metadata instead of unbounded payload dumps.
4. **Return Self-Correcting Protocol Errors (`isError: true`)**:
   - Raise `MCPServerError` (`from mcp.server import MCPServerError` in Python `mcp` SDK v2) or return `CallToolResult(isError=True)` with concrete parameter-fix instructions rather than raw stack traces.
5. **Harden Inputs Against Injection & Traversal (`MCP-SEC-003`)**:
   - Validate IDs/URLs strictly, forbid shell interpolation, and enforce `is_relative_to` on file paths.
6. **Verify Schema Cost & Tool Disambiguation**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" .` and `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py" -- <server_cmd>`.
