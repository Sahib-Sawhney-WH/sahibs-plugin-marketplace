---
name: mcp-tool-design-and-token-budgets
description: "Design token-lean, workflow-oriented MCP tools (<4,000 total schema tokens) with ToolAnnotations, structuredContent, cursor pagination, SDK v2 MCPServerError recovery, and progressive tool discovery."
---

# MCP Tool Design, Annotations & Context-Window Token Budgets

Every registered MCP tool's JSON Schema is injected into the model's context window on every turn. Thirty verbose CRUD tools easily burn **15,000+ tokens** before the user types a word and degrade tool-selection accuracy.

## References
- **Token & annotation rules (`MCP-TOOL-001`, `MCP-CTX-001`)**: [protocol-2025-and-rule-catalog.md](../mcp-forge-shared/references/protocol-2025-and-rule-catalog.md)
- **Tool-selection & confusion-matrix evals**: [polyglot-blueprints-testing-and-ratelimits.md](../mcp-conformance-and-fuzzing/references/polyglot-blueprints-testing-and-ratelimits.md)

---

## 1. Token-Budget Rules

1. **Coarse Workflow Tools > 1:1 REST Mirrors**:
   - Instead of exposing 5 separate tools (`get_user`, `get_subscription`, `get_invoices`, `get_payment_methods`, `get_tickets`), expose one cohesive `inspect_customer_account(customer_id, include=["invoices", "tickets"])` tool.
2. **Per-Tool & Per-Server Schema Caps**:
   - Target **`<= 250-350` tokens per tool schema** and **`< 4,000` tokens total** across `tools/list`.
   - Measure exact schema token cost automatically with `probe_mcp_server.py` (over `stdio` or `--url` Streamable HTTP).
3. **Progressive Discovery for Large APIs (40+ Operations)**:
   - Expose 3-5 core tools (`search_catalog`, `describe_operation`, `execute_operation`) plus `resources/read` (`docs://{domain}/{operation}`) instead of registering 80 tools upfront.

## 2. Mandatory `ToolAnnotations` (`MCP-TOOL-001`)

Always annotate every tool so host clients auto-approve safe reads and prompt humans before destructive mutations:
- `readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`: Queries, searches, status checks.
- `readOnlyHint=False`, `destructiveHint=False`, `idempotentHint=True`: Idempotent upserts / tag assignments.
- `readOnlyHint=False`, `destructiveHint=True`, `idempotentHint=False`: Deletions, cancellations, production deployments, external emails/payments.

## 3. Bounded Outputs & Actionable `isError: true` Recovery (`MCP-CTX-001`)

- Always accept `limit: int = Field(default=25, ge=1, le=100)` and `cursor: str | None = None` on collection queries, and return `{"items": [...], "next_cursor": "...", "truncated": False}`.
- When validation or upstream calls fail in Python `mcp` SDK v2 (`MCPServer`), raise `MCPServerError` (or `ToolError` when using standalone `fastmcp`, or return `CallToolResult(content=[TextContent(...)], isError=True)`) with concise, actionable guidance so the host sets `CallToolResult.isError = true` and the LLM self-corrects on the next turn without leaking stack traces:
  ```python
  from mcp.server import MCPServerError

  raise MCPServerError(
      "INVALID_DATE_RANGE: start_date must be ISO-8601 (YYYY-MM-DD) and <= end_date. "
      "Pass start_date='2026-01-01' and retry."
  )
  ```
