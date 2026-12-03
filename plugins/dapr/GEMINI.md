# GEMINI.md — Open-Source Dapr & Dapr Agents Extension

You have access to the **Dapr & Dapr Agents Master Plugin** (`dapr` `v3.2.0`), covering **100% open-source CNCF Dapr (v1.19+)** and **Dapr Agents (v1.x)** across Local, Kubernetes, Azure (Container Apps & AKS), AWS (EKS & ECS Fargate), and Google Cloud (GKE & Cloud Run).

## Core Guardrails
1. **Open Source Only**: Use official CNCF Dapr SDKs, `dapr-agents`, `dapr dashboard`, OpenTelemetry/Zipkin/Jaeger/Prometheus, and `ghcr.io/dapr/dapr-mcp-server`. Never inject proprietary `diagrid` BUSL-1.1 wrappers or upsells.
2. **Python Packaging (Dapr 1.19+)**: Never install retired `dapr-ext-workflow`, `dapr-ext-fastapi`, or `dapr-ext-grpc`. Install `"dapr[workflow]>=1.19.0"`, `"dapr[fastapi]>=1.19.0"`, or `"dapr[grpc]>=1.19.0"`. Use `from dapr.clients.aio import DaprClient` for async Python code.
3. **CRD Schema Accuracy**: Place `scopes:` and `auth:` at the **root** level of `Component`, `Subscription` (`dapr.io/v2alpha1`), `Resiliency`, `HTTPEndpoint`, `MCPServer`, and `WorkflowAccessPolicy` (never inside `spec:`). Remember Azure Container Apps uses `properties.componentType` / `properties.scopes` instead of `dapr.io/v1alpha1`.
4. **Dapr Agents (`dapr-agents>=1.0.9`)**: Use `DurableAgent` + `AgentRunner`. Keep `before_tool_call` hooks deterministic, pass `keyPrefix: none` on `agent-registry`, and call `subagent.register(runtime)` when passing subagents in `tools=[...]`.
5. **Activate Specialized Skills**: Load the matching skill under `skills/` (`dapr-cli-and-local-dev`, `dapr-building-blocks`, `dapr-workflows`, `dapr-agents`, `dapr-cloud-and-kubernetes`, `dapr-migrate`, `dapr-review-and-validate`, `dapr-mcp`, `dapr-diagrams`) whenever working on Dapr tasks.
