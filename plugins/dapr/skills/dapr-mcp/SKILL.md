---
name: dapr-mcp
description: Connects AI coding agents and applications to the official 28-tool Dapr MCP Server (dapr/dapr-mcp-server over stdio or Streamable HTTP) and configures sidecar MCPServer resources with durable workflow middleware. Use when exposing Dapr building blocks or workflows over MCP or wiring MCP tools into Dapr Agents.
---

# Dapr & Model Context Protocol (MCP)

Covers both sides of open-source Dapr MCP integration:
1. **Connecting Your Coding Agent / IDE / Remote Client to Live Dapr Infrastructure** via the official CNCF [`dapr/dapr-mcp-server`](https://github.com/dapr/dapr-mcp-server) (`ghcr.io/dapr/dapr-mcp-server`, **28 dynamic gRPC-backed tools** including 10 Workflow lifecycle tools).
2. **Connecting Your Dapr Applications & `DurableAgent`s to External MCP Servers** via the Dapr 1.19+ `kind: MCPServer` CRD (durable workflow-backed tool execution + middleware hooks, auto-discovered in `dapr-agents>=1.0.4`) or `dapr_agents.tool.mcp.MCPClient`.

## Workflow

1. **Clarify Which MCP Direction the User Wants**:
   - *"Give Claude Code / Cursor / Antigravity / Copilot / Gemini CLI live tools to inspect & call my Dapr sidecar and workflows"* -> Configure **`dapr/dapr-mcp-server`** (Section 1 of [`references/mcp-server-and-resources.md`](./references/mcp-server-and-resources.md)).
   - *"Give my `DurableAgent` or Dapr Workflow app access to MCP tools with durable retries, OAuth2/SPIFFE auth, and rate-limit/PII/audit middleware"* -> Configure **`kind: MCPServer`** CRD + `MCPClient` (`dapr_agents.tool.mcp`) / `DurableAgent` auto-discovery (Section 2 of [`references/mcp-server-and-resources.md`](./references/mcp-server-and-resources.md)).
2. **Critical Configuration & Security Rules**:
   - **Docker `stdio` Trap**: Upstream `ghcr.io/dapr/dapr-mcp-server` sets `CMD ["--http", "0.0.0.0:8080"]` in its `Dockerfile`. When running over `stdio` via `docker run -i`, you **MUST** pass `"--no-healthcheck"` before the image name AND `"--http="` after the image name, otherwise the container starts an HTTP server instead of reading `stdio` and hangs MCP clients.
   - **Remote HTTP Auth**: `dapr-mcp-server` supports `stdio` and `--http <addr>` (`streamable-http` only; no legacy `sse` server mode). On `--http`, configure `AUTH_MODE` (`oidc`, `spiffe`, `dapr-sentry`, or `hybrid`); never set removed `AUTH_ENABLED` or `AUTH_SKIP_PATHS` env vars (they fail startup).
   - **Least Privilege**: `dapr-mcp-server` advertises `ReadOnlyHint` / `DestructiveHint` MCP tool annotations (there is no `--read-only` CLI flag); enforce data-plane boundaries via `DAPR_API_TOKEN`, root `scopes:`, `SecretStore` `allowedSecrets`, and `WorkflowAccessPolicy`, and restrict agent tool sets via `AgentMCPConfig(allowed_tools={...})`.
   - Validate `kind: MCPServer` YAML with `python "${CLAUDE_SKILL_DIR}/../dapr-review-and-validate/scripts/validate_dapr.py" <file.yaml>`.
