---
description: "Scaffold a complete multi-service Dapr 1.19+ monorepo with collision-free dapr.yaml, shared components, resiliency, and cloud IaC"
---

# `/dapr:project` - Multi-Service Dapr Monorepo Scaffolder

Create a polyglot or single-language multi-service Dapr 1.19+ system wired for `dapr run -f .` locally and Kubernetes / Cloud production.

## Generated Architecture

```text
<project-name>/
├── dapr.yaml                    # Collision-free appID, appPort, daprHTTPPort, daprGRPCPort, metricsPort
├── resources/                   # Local shared components (statestore, pubsub, Subscription v2alpha1, Resiliency)
├── services/
│   ├── <service-a>/             # Language SDK service + Dockerfile
│   └── <service-b>/             # Language SDK service + Dockerfile
├── deploy/
│   ├── docker-compose.yaml      # Sidecar network_mode: "service:<app>"
│   └── k8s-or-aca/              # Scoped production manifests
└── README.md
```

## Built-In Blueprints (`--template`)

- `ecommerce`: `orders-api` (Pub/Sub + Saga Workflow) + `inventory-service` (State/Actors) + `payment-service` (Idempotent Activity/Consumer)
- `ai-agents`: `coordinator-agent` (`DurableAgent` + `OrchestrationMode.AGENT`) + specialist `DurableAgent`s + shared `agent-registry` (`keyPrefix: none`)
- `iot`: `ingest-gateway` + `device-actor` (Virtual Actors + Reminders) + `alert-worker`

Always validate the scaffolded repo with `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" <project-name>` before finishing!

## Examples

```text
/dapr:project acme-commerce --template ecommerce --lang python
/dapr:project support-swarm --template ai-agents
/dapr:project platform --services "gateway,orders,billing" --lang dotnet
```
