---
description: "Configure the official 28-tool dapr-mcp-server for coding agents or scaffold sidecar MCPServer CRDs with OAuth2/SPIFFE auth and durable workflow middleware"
---

# `/dapr:mcp` - Dapr MCP Server & Sidecar `MCPServer` Setup

Configure or scaffold **Model Context Protocol (MCP)** integrations with Dapr using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-mcp/SKILL.md`.

## Two Supported Modes

1. **Connect Coding Agent / Remote Client to Live `dapr-mcp-server` (`ghcr.io/dapr/dapr-mcp-server`)**:
   - Exposes **28 live Dapr sidecar tools** (including 10 Workflow tools, State + Transactions, Pub/Sub, Bindings, Secrets, Actors, Lock, Crypto, Conversation AI, and Service Invocation).
   - **Docker `stdio` setup**: Generate `.mcp.json` using `--no-healthcheck` and trailing `--http=` (required because upstream `Dockerfile` sets `CMD ["--http", "0.0.0.0:8080"]`!).
   - **Kubernetes / Remote Streamable HTTP setup**: Configure `--http :8080`, `/livez` + `/readyz` + `/startupz` probes, and `AUTH_MODE` (`oidc`, `spiffe`, `dapr-sentry`, or `hybrid` - never legacy `AUTH_ENABLED`).
2. **Declare Sidecar `kind: MCPServer` (`dapr.io/v1alpha1`, Dapr 1.18+)**:
   - Auto-discovered by `DurableAgent` (`dapr-agents>=1.0.4`) and callable from Python via `from dapr.ext.workflow import DaprMCPClient` (or async `from dapr.ext.workflow.aio import DaprMCPClient` in Dapr `1.19+`).
   - Configure **exactly one** transport (`streamableHTTP`, `sse`, or `stdio`), transport-level `auth` (`secretStore`, `oauth2`, or `spiffe` JWT), root `scopes:`, and optional durable workflow middleware (`beforeCallTool`, `afterCallTool`, `afterListTools` with `mutate: true`).
   - Validate generated YAML with `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" <file>`.

## Examples

```text
/dapr:mcp setup-local
/dapr:mcp server github-tools --url https://mcp.internal/mcp --middleware pii-redact
/dapr:mcp deploy-k8s --auth spiffe
```
