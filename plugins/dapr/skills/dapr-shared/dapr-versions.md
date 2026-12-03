# Open-Source Dapr & Dapr Agents Version Matrix (Late 2026)

Single source of truth for open-source CNCF Dapr runtime, CLI, SDK, Helm, MCP, and `dapr-agents` versions.

## Runtime, CLI, Helm & Official MCP

| Artifact | Recommended Version | Notes |
| :--- | :--- | :--- |
| **Dapr Runtime (`daprd`)** | `1.19.x` (`>=1.19.1`) | Jobs API is stable (`/v1.0/jobs`); Workflow delta history, patching/versioning, `MCPServer`, and `WorkflowAccessPolicy` included. |
| **Dapr CLI (`dapr`)** | `1.19.x` (`>=1.18.0`) | Installs `dapr_redis`, `dapr_placement`, `dapr_scheduler`, `dapr_zipkin` on `dapr init`. |
| **Dapr Helm Chart (`dapr/dapr`)** | `1.19.x` | Repo `https://dapr.github.io/helm-charts/`. Supports `global.ha.enabled=true` and optional `global.scheduler.placement.enabled`. |
| **Dapr Dashboard** | `dapr dashboard` / `0.15+` | Official open-source UI (`http://localhost:8080` locally or `dapr dashboard -k` in Kubernetes). |
| **Dapr MCP Server** | `ghcr.io/dapr/dapr-mcp-server:latest` | Official Go MCP server (`github.com/dapr/dapr-mcp-server`) exposing live sidecar building blocks to AI tools. |

## Language SDKs & Agent Frameworks (100% Apache-2.0 / MIT)

| Ecosystem | Package | Version | Important Notes |
| :--- | :--- | :--- | :--- |
| **Python (`>=3.11,<3.15`)** | `dapr` | `>=1.19.0` | Core sync (`dapr.clients.DaprClient`) & async (`dapr.clients.aio.DaprClient`) SDK + Actors. |
| **Python** | `dapr[workflow]` | `>=1.19.0` | Replaces retired `dapr-ext-workflow`. Always quote brackets in shells: `uv add "dapr[workflow]>=1.19.0"`. |
| **Python** | `dapr[fastapi]` | `>=1.19.0` | Replaces retired `dapr-ext-fastapi` (`DaprApp`, `DaprActor`). |
| **Python** | `dapr[grpc]` | `>=1.19.0` | Replaces retired `dapr-ext-grpc` (`App` gRPC callback server). |
| **Python (`>=3.11,<3.15`)** | `dapr-agents` | `>=1.0.9` | Official CNCF Dapr Agents framework (`DurableAgent`, `AgentRunner`, `DaprChatClient`, `Hooks`, `MCPClient`). Optional extras: `dapr-agents[drasi]`, `dapr-agents[claude]`, `dapr-agents[vectorstore]` (`<3.14`). |
| **.NET (`net8.0`–`net10.0`)** | `Dapr.Client` | `1.19.1+` | Core client for State, Pub/Sub, Service Invocation, Secrets, Config, Lock, Crypto. |
| **.NET** | `Dapr.AspNetCore` | `1.19.1+` | ASP.NET Core integration (`AddDaprClient`, `UseCloudEvents`, `MapSubscribeHandler`). |
| **.NET** | `Dapr.Workflow` | `1.19.1+` | Durable Workflows (`AddDaprWorkflow`, `AddDaprWorkflowVersioning`, `context.IsPatched`). |
| **.NET** | `Dapr.Actors` / `Dapr.Actors.AspNetCore` | `1.19.1+` | Virtual Actors runtime, timers, reminders. |
| **.NET** | `Dapr.Messaging` | `1.19.1+` | Streaming Pub/Sub subscriptions (`DaprPublishSubscribeClient`) without inbound HTTP port. |
| **.NET** | `Dapr.Jobs` | `1.19.1+` | Official Jobs API client & callback handler (`AddDaprJobsClient`, `MapDaprScheduledJobHandler`). |
| **.NET** | `Dapr.AI` & `Dapr.AI.Microsoft.Extensions` | `1.19.1+` | Official Apache-2.0 Dapr Conversation client + `Microsoft.Extensions.AI` `IChatClient` adapter. |
| **.NET Aspire** | `CommunityToolkit.Aspire.Hosting.Dapr` | `9.x+` / `13.x+` | Open-source .NET Aspire AppHost Dapr sidecar integration (`WithDaprSidecar`). |
| **TypeScript / Node.js (`22+`)** | `@dapr/dapr` | `3.19.0+` | Full client/server SDK + `WorkflowRuntime`, `ctx.isPatched`, `client.jobs.*`, `server.jobs.listen`. |
| **Java (`JDK 17+`)** | `io.dapr.spring:dapr-spring-bom` | `1.19.1+` | Spring Boot 4 (`4.0.8+`) BOM resolving `dapr-spring-boot-starter`, Workflows, `@Topic`, `DaprMessagingTemplate`. |
| **Java (`JDK 17+`)** | `io.dapr:dapr-sdk` / `dapr-sdk-workflows` | `1.19.1+` | Plain Java / Quarkus / Micronaut Dapr SDK. |
| **Go (`1.23+`)** | `github.com/dapr/go-sdk` | `v1.13+` | Official Go SDK (`client`, `service/http`, `service/grpc`, `workflow`, `actor`). |

## Retired / Forbidden Packages

| Do NOT Use | Use Instead | Reason |
| :--- | :--- | :--- |
| `dapr-ext-workflow` *(on Dapr `>=1.19.0`)* | `"dapr[workflow]>=1.19.0"` | Folded into `dapr[workflow]` in Dapr `1.19.0`; mixing `dapr>=1.19.0` with `dapr-ext-*` causes duplicate module path collisions. *(Note: On legacy clusters intentionally pinned to Dapr `1.15–1.18`, e.g., AKS `Microsoft.Dapr` `1.17.x`, keep matching `dapr==1.17.x` + `dapr-ext-workflow==1.17.x` until upgrading runtime + SDK together.)* |
| `dapr-ext-fastapi` *(on Dapr `>=1.19.0`)* | `"dapr[fastapi]>=1.19.0"` | Folded into `dapr[fastapi]` in Dapr `1.19.0` (matching `<1.19` pins remain valid on `1.15–1.18` runtimes). |
| `dapr-ext-grpc` *(on Dapr `>=1.19.0`)* | `"dapr[grpc]>=1.19.0"` | Folded into `dapr[grpc]` in Dapr `1.19.0` (matching `<1.19` pins remain valid on `1.15–1.18` runtimes). |
| `from dapr_agents import Agent, AssistantAgent, WorkflowApp` | `from dapr_agents import DurableAgent, AgentRunner` | Legacy pre-1.0 `dapr-agents` classes removed/deprecated in v1.0 GA. |
| `diagrid[...]` / `Diagrid.AI.*` | `dapr-agents` (Python) / `Dapr.AI` + `Dapr.Workflow` (.NET) | Proprietary BUSL-1.1 packages with external telemetry; this plugin targets 100% open-source CNCF Dapr. |
