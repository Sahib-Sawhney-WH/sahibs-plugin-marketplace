---
description: "Design workflow-oriented MCP tools with ToolAnnotations, bounded schemas (<350 tokens/tool), cursor pagination, and actionable LLM error recovery"
---

# `/mcp-forge:tool` - Design Token-Lean MCP Tools

Design or refactor MCP tools using `skills/mcp-tool-design-and-token-budgets/SKILL.md`: consolidate chatty CRUD endpoints into coarse workflow tools, declare `readOnlyHint`/`destructiveHint`/`idempotentHint`, add `limit`/`cursor` pagination, and verify token footprint with `probe_mcp_server.py`.
