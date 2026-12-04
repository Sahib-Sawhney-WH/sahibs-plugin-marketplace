---
description: "Bundle Agent Skills (SKILL.md), MCP prompts/list workflows, and skill:// progressive-disclosure resources into an MCP server"
---

# `/mcp-forge:skills` - Bundle Agent Skills & Prompts Over MCP

Expose bundled `SKILL.md` domain playbooks and guided slash prompts directly through an MCP server using `mcp-skills-prompts-and-resources`.

## Execution Checklist
1. **Separate Execution Primitives From Reference Knowledge**:
   - Keep `tools/list` lean (`5-15` focused tools, `< 4,000` total schema tokens) and move multi-step playbooks, query dialects, and examples into `skills/<topic>/SKILL.md`.
2. **Register Progressive-Disclosure `skill://` Resources**:
   - Using `from mcp.server import MCPServer` (official `mcp` SDK v2), expose `@mcp.resource("skill://catalog")` and `@mcp.resource("skill://{skill_name}")`.
   - Sanitize `skill_name` and assert `target.resolve().is_relative_to(SKILLS_DIR.resolve())` (`MCP-SEC-003`) before reading files.
3. **Add Guided `@mcp.prompt()` Workflows**:
   - Register high-value `prompts/list` workflows (such as `incident-triage`, `cost-audit`, or `safe-rollout`) that instruct the client which `skill://` resource to read and which tools to invoke in order.
4. **Leverage `2026-07-28` Cacheable Lists**:
   - Keep `resources/list` and `prompts/list` deterministic so `2026-07-28` stateless HTTP clients and gateways can cache catalog metadata with zero idle token cost.
5. **Validate & Probe**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-review-and-validate/scripts/validate_mcp_server.py" .` and `python "${CLAUDE_PLUGIN_ROOT}/skills/mcp-conformance-and-fuzzing/scripts/probe_mcp_server.py" -- <server_cmd>` to confirm resources and prompts register cleanly.
