---
description: "Initialize a new Dapr 1.19+ microservice, durable workflow, actor, or AI agent project across Python, .NET, TypeScript, Go, or Java"
---

# `/dapr:init` - Dapr Project Initializer (v1.19+)

Scaffold a production-ready, 100% open-source CNCF Dapr 1.19+ service using the `dapr-building-blocks`, `dapr-workflows`, `dapr-agents`, and `dapr-cli-and-local-dev` skills.

## Workflow

1. **Gather Requirements** (infer from `$ARGUMENTS` or ask briefly):
   - **Language / Framework**: Python (`FastAPI` + `"dapr[fastapi]>=1.19.0"`), .NET (`ASP.NET Core` + `Dapr.AspNetCore 1.19.1+`), TypeScript (`@dapr/dapr 3.19.0+`), Go (`github.com/dapr/go-sdk`), or Java (`dapr-spring-bom 1.19.1+`).
   - **Workload Type**: `microservice` (State + Pub/Sub + Service Invocation), `workflow` (Durable Workflow), `actor` (Virtual Actor), or `agent` (`dapr-agents` `DurableAgent` + `AgentRunner`).
   - **Deployment Target**: Local (`dapr.yaml`), Kubernetes, Azure Container Apps, AWS EKS/ECS, or GCP GKE/Cloud Run.
2. **Verify Local Prerequisites**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-cli-and-local-dev/scripts/check_dapr_env.py"` to check Dapr CLI and runtime initialization.
3. **Scaffold Project**:
   - Follow language rules in `${CLAUDE_PLUGIN_ROOT}/skills/dapr-building-blocks/SKILL.md` (e.g., Python async routes MUST import `from dapr.aio.clients import DaprClient`, never hallucinated `dapr.clients.aio` or retired `dapr-ext-*` packages on Dapr `1.19+`).
   - Generate collision-free `dapr.yaml` (`appID`, `appPort`, `daprHTTPPort`, `daprGRPCPort`, `metricsPort`, `common.logLevel: info`) and `./resources/` manifests with **root-level** `scopes:` and `auth:`.
   - Include `/healthz` readiness/liveness endpoints and multi-stage `Dockerfile` running as a non-root user.
4. **Verify**:
   - Run language build/compile check and `python "${CLAUDE_PLUGIN_ROOT}/skills/dapr-review-and-validate/scripts/validate_dapr.py" . --mode local`.

## Examples

```text
/dapr:init orders-api --lang python --type microservice
/dapr:init checkout-orchestrator --lang dotnet --type workflow
/dapr:init support-triage --lang python --type agent
```
