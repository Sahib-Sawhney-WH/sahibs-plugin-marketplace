# AGENTS.md — Open-Source Dapr & Dapr Agents Master Plugin

This plugin equips AI coding agents with comprehensive, source-verified capabilities for **100% open-source CNCF Dapr (v1.19+)** and **Dapr Agents (v1.x)** across **Python, .NET, TypeScript/Node.js, Go, and Java**, covering local development through production deployments on **Kubernetes, Azure (Container Apps & AKS), AWS (EKS & ECS Fargate), Google Cloud (GKE & Cloud Run), and Docker Compose**.

All skills follow the open [Agent Skills specification (`agentskills.io`)](https://agentskills.io) with progressive disclosure so context stays lightweight until a specific workflow is triggered.

## Skill Routing Table

| Skill | When to Activate |
| :--- | :--- |
| [`skills/dapr-cli-and-local-dev`](./skills/dapr-cli-and-local-dev/SKILL.md) | Installing/checking Dapr CLI, `dapr init` vs `dapr init --slim`, Multi-App Run (`dapr.yaml`), Docker Compose sidecars, .NET Aspire (`CommunityToolkit.Aspire.Hosting.Dapr`), and open-source `dapr dashboard`. |
| [`skills/dapr-building-blocks`](./skills/dapr-building-blocks/SKILL.md) | Scaffolding or integrating State Management, Pub/Sub (declarative/programmatic/streaming), Service Invocation & `HTTPEndpoint`, Jobs (`/v1.0/jobs`), Virtual Actors, Secrets, Configuration API, Bindings, Distributed Lock, Cryptography, and Conversation API (`/v1.0-alpha2/conversation`) in Python, .NET, TypeScript, Go, or Java. |
| [`skills/dapr-workflows`](./skills/dapr-workflows/SKILL.md) | Creating, adding, scaling, or versioning durable Dapr Workflows (chaining, fan-out/fan-in, child workflows, external events, sagas, determinism, `is_patched`/`IsPatched`, named versioning, `WorkflowAccessPolicy`, diagram/BPMN-to-workflow). |
| [`skills/dapr-agents`](./skills/dapr-agents/SKILL.md) | Building open-source AI agents and multi-agent orchestrations with `dapr-agents` (`DurableAgent`, `AgentRunner`, `DaprChatClient`, `@tool`, Agents-as-Tools, Hooks & HITL `RequireApproval`, `MCPServer` auto-discovery & `MCPClient`, `agent-registry`, hot-reload, Drasi, observability) or .NET `Dapr.AI` (`IChatClient`) + `Dapr.Workflow`. |
| [`skills/dapr-cloud-and-kubernetes`](./skills/dapr-cloud-and-kubernetes/SKILL.md) | Deploying Dapr or Dapr Agents to Kubernetes (Helm HA, mTLS/Sentry, pod annotations, graceful shutdown, KEDA, Dapr Shared), Azure Container Apps (Bicep/CLI, `daprComponents` schema, Managed Identity), AKS, AWS EKS (Pod Identity/IRSA), AWS ECS Fargate, GCP GKE (Workload Identity), or Google Cloud Run (multi-container sidecars), plus `Resiliency` & zero-trust security. |
| [`skills/dapr-migrate`](./skills/dapr-migrate/SKILL.md) | Incrementally migrating an existing Python, .NET, TypeScript, Go, or Java codebase to Dapr building blocks and workflows with an upfront Migration Assessment Report and per-step verification. |
| [`skills/dapr-review-and-validate`](./skills/dapr-review-and-validate/SKILL.md) | Auditing Dapr code, workflows, pub/sub, agents, CRDs, Kubernetes workloads, `dapr.yaml`, HTTP middleware, and Azure Container Apps components, or running `scripts/validate_dapr.py`, `scripts/validate_dapr_code.py`, and `scripts/generate_resource.py`. |
| [`skills/dapr-mcp`](./skills/dapr-mcp/SKILL.md) | Connecting AI coding assistants or agents to `ghcr.io/dapr/dapr-mcp-server` or declaring sidecar `kind: MCPServer` resources with durable workflow middleware. |
| [`skills/dapr-diagrams`](./skills/dapr-diagrams/SKILL.md) | Drawing Dapr architecture diagrams in the official `docs.dapr.io` SVG/PNG style or clean Mermaid diagrams. |
| [`skills/dapr-shared`](./skills/dapr-shared/SKILL.md) | Shared version pins, verified CRD schemas, component templates, and review report formats referenced by the skills above (`../dapr-shared/...`). Not directly user-invoked. |

## Non-Negotiable Dapr Engineering Invariants

1. **100% Open Source**: Never introduce proprietary BUSL-1.1 packages (`diagrid[...]`, `Diagrid.AI.*`), Scarf telemetry, Catalyst lock-in, or `diagrid-dev-dashboard` upsells unless explicitly requested by the user.
2. **Dapr 1.19+ Python Extras**: `dapr-ext-workflow`, `dapr-ext-fastapi`, and `dapr-ext-grpc` were folded into `dapr[...]` in Dapr `1.19.0`. On Dapr `1.19+`, always use `"dapr[workflow]>=1.19.0"`, `"dapr[fastapi]>=1.19.0"`, and `"dapr[grpc]>=1.19.0"` (only keep matching `dapr-ext-*` when intentionally pinned to `1.15–1.18`). Use `from dapr.clients.aio import DaprClient` for `async with` calls.
3. **CRD Root `scopes` & `auth`**: On `Component`, `Subscription` (`dapr.io/v2alpha1`), `Resiliency`, `HTTPEndpoint`, `MCPServer`, and `WorkflowAccessPolicy`, `scopes:` and `auth:` sit at the **root** level (never inside `spec:`). `Configuration` has no `scopes:` field and defaults `mtls.enabled` to `true` in Kubernetes. Azure Container Apps uses `Microsoft.App/managedEnvironments/daprComponents` (`properties.componentType`, `properties.scopes`).
4. **Workflow & Hook Determinism**: Never run wall-clock, random, UUID, or I/O operations inside workflow orchestrators or `dapr-agents` `before_tool_call` hooks. Put side effects in idempotent Activities and guard breaking workflow changes with `is_patched` / `IsPatched` or named versioning.
5. **Pub/Sub, Jobs & Registry Gotchas**: Use `rawPayload: "true"` (never `isRawPayload`), cast numeric CEL matches with `int()`, return `RETRY` on transient failures and `DROP` on poison messages (never `SUCCESS` on unhandled errors), mount Dapr Jobs callbacks at root `POST /job/{name}`, and set `keyPrefix: none` on multi-agent `agent-registry` state stores.
