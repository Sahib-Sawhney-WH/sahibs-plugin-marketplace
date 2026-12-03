---
name: dapr-mcp
description: Connects AI coding agents and applications to the official open-source Dapr MCP Server (dapr/dapr-mcp-server) and configures sidecar MCPServer resources with durable workflow middleware. Use when exposing Dapr building blocks over Model Context Protocol or wiring MCP tools into Dapr Agents.
---

# Dapr & Model Context Protocol (MCP)

Covers both sides of open-source Dapr MCP integration:
1. **Connecting Your Coding Agent / IDE to Live Dapr Infrastructure** via the official CNCF [`dapr/dapr-mcp-server`](https://github.com/dapr/dapr-mcp-server) (`ghcr.io/dapr/dapr-mcp-server`).
2. **Connecting Your Dapr Applications & `DurableAgent`s to External MCP Servers** via the Dapr 1.18+ `kind: MCPServer` CRD (durable workflow-backed tool execution + middleware hooks) or `dapr_agents.tool.mcp.MCPClient`.

## Workflow

1. **Clarify Which MCP Direction the User Wants**:
   - *"Give Claude Code / Cursor / Antigravity / Copilot / Gemini CLI live tools to inspect & call my Dapr sidecar"* -> Configure **`dapr/dapr-mcp-server`** (Section 1 of [`references/mcp-server-and-resources.md`](./references/mcp-server-and-resources.md)).
   - *"Give my `DurableAgent` or Dapr Workflow app access to MCP tools with durable retries, OAuth2/SPIFFE auth, and rate-limit/PII/audit middleware"* -> Configure **`kind: MCPServer`** CRD + `DaprMCPClient` / `DurableAgent` auto-discovery (Section 2 of [`references/mcp-server-and-resources.md`](./references/mcp-server-and-resources.md)).
2. **Apply Least-Privilege Tool & Secret Scoping**:
   - Always set `DAPR_API_TOKEN` when connecting `dapr-mcp-server` to non-local sidecars.
   - Use `AgentMCPConfig(allowed_tools={...})` on `DurableAgent` or `MCPClient(allowed_tools={...})` so agents only receive the subset of MCP tools they need.
   - Validate `kind: MCPServer` YAML with `python skills/dapr-review-and-validate/scripts/validate_dapr.py <file.yaml>` (enforces that **exactly one** of `streamableHTTP`, `sse`, or `stdio` is set and `scopes:` sits at root level).
