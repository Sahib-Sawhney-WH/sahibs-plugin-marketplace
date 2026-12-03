# GitHub Copilot Instructions - Open-Source Dapr & Dapr Agents

Follow the rules in [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md), and consult the progressive-disclosure skills under [`skills/`](../skills/) when assisting with Dapr or Dapr Agents:

- **Open Source Only**: Use official CNCF Dapr (`1.19+`), `dapr-agents` (`1.x`), `Dapr.AI` (.NET), and `ghcr.io/dapr/dapr-mcp-server`. Do not introduce proprietary `diagrid` BUSL-1.1 wrappers.
- **Python 1.19+**: Use `"dapr[workflow]"`, `"dapr[fastapi]"`, `"dapr[grpc]"` on Dapr `1.19+` (`dapr-ext-*` was folded into `dapr[...]` in `1.19.0`; only keep matching `dapr-ext-*` on intentionally pinned `1.15-1.18` stacks), `from dapr.aio.clients import DaprClient` for async building blocks (never `dapr.clients.aio`), and `from dapr.ext.workflow.aio import DaprWorkflowClient` (`1.19+`) for async workflow scheduling.
- **CRD Schemas**: `scopes:` is a root-level field on `Component`, `Subscription` (`v2alpha1`), `Resiliency`, `HTTPEndpoint`, `MCPServer`, and `WorkflowAccessPolicy`; `auth:` is root-level on `Component`, `Subscription`, and `HTTPEndpoint` (`MCPServer` puts `auth` under `spec.endpoint.{streamableHTTP,sse}.auth`). Azure Container Apps Dapr components use ARM/Bicep `properties.componentType` and `properties.scopes`.
- **Dapr Agents**: Use `DurableAgent` + `AgentRunner`, `DaprChatClient`, `@tool(args_model=...)`, deterministic `before_tool_call` hooks, and `keyPrefix: none` on `agent-registry`.
