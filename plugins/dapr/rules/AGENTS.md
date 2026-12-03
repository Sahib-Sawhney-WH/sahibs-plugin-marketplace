# Open-Source Dapr (v1.19+) & Dapr Agents (v1.x) Rules

Follow these core engineering invariants whenever creating, editing, migrating, reviewing, or deploying Dapr or Dapr Agents workloads. Load the specialized `dapr-*` skills on demand for step-by-step templates, cloud architectures, and validation scripts.

## 1. Pure CNCF Open-Source Policy
- Use **only** official Apache-2.0 CNCF Dapr packages, `dapr-agents`, `dapr dashboard`, OpenTelemetry/Zipkin/Jaeger/Prometheus/Grafana, and `ghcr.io/dapr/dapr-mcp-server`.
- **Never** add proprietary BUSL-1.1 packages (`diagrid[...]`, `Diagrid.AI.Microsoft.AgentFramework`), Scarf telemetry, Catalyst links, or `diagrid-dev-dashboard` prompts unless the user explicitly asks for them.
- For .NET AI / durable agents, use official open-source `Dapr.AI` + `Dapr.AI.Microsoft.Extensions` (`IChatClient`) + `Dapr.Workflow`.

## 2. SDK & Packaging Correctness (Dapr 1.19+ & Legacy Pins)
- **Python (`>=3.11`)**: `dapr-ext-workflow`, `dapr-ext-fastapi`, `dapr-ext-grpc`, `dapr-ext-langgraph`, `dapr-ext-strands`, and `flask-dapr` are **retired** as standalone PyPI packages starting in Dapr `1.19.0`. On Dapr `1.19+`, install extras on `dapr` instead (always quote brackets in shells): `"dapr[workflow]>=1.19.0"`, `"dapr[fastapi]>=1.19.0"`, `"dapr[grpc]>=1.19.0"`. *(Exception: On repos intentionally pinned to Dapr `1.15-1.18`, e.g., matching an AKS `Microsoft.Dapr` `1.17.x` extension, keep matching `dapr==1.17.x` + `dapr-ext-workflow==1.17.x` until upgrading runtime and SDK together. When uninstalling `dapr-ext-*` after upgrading, run `pip install --force-reinstall --no-deps dapr` to restore shared `dapr/ext/*` files.)*
- **Python Sync vs Async**: `from dapr.clients import DaprClient` is synchronous (`with DaprClient() as c:`). Inside `async def` routes/tools, use **`from dapr.aio.clients import DaprClient`** (`async with DaprClient() as c:`) - NEVER `from dapr.clients.aio import DaprClient` (`ModuleNotFoundError`!). For async workflow scheduling on `1.19+`, use `from dapr.ext.workflow.aio import DaprWorkflowClient`.
- **Python Secret & Conversation Gotchas**: `client.get_secret(store_name, key)` returns `.secret` (`dict[str, str]`), not `.data`; `DaprClient` exposes `converse_alpha2(...)` (there is no `.converse(...)` method).
- **.NET (`net8.0`-`net10.0`)**: `Dapr.Client`, `Dapr.AspNetCore`, `Dapr.Workflow`, `Dapr.Actors`, `Dapr.Messaging` (streaming pub/sub), `Dapr.Jobs` (Jobs API), `Dapr.AI` & `Dapr.AI.Microsoft.Extensions` (`1.19.1+`). Note `GetWorkflowStateAsync` returns non-null `WorkflowState` where missing instances have `!state.Exists` (never check `state is null`), and `Workflow<TIn, TOut>` forbids constructor DI (`DAPR1305`).
- **TypeScript/Node.js (`Node 22+`)**: `@dapr/dapr` (`3.19.0+`), including `client.jobs.*`, `WorkflowRuntime`, `DaprWorkflowClient`, and `ctx.isPatched(...)`. Note `client.invoker.invoke(appId, methodName, HttpMethod.POST, data)` takes `HttpMethod` as the 3rd parameter.
- **Java (`JDK 17+`)**: `io.dapr.spring:dapr-spring-bom:1.19.1+` (Spring Boot 4) or `io.dapr:dapr-sdk:1.19.1+`.
- **Go**: `github.com/dapr/go-sdk` (`client`, `service`, `workflow`, `actor`).

## 3. Dapr Resource & CRD Schema Rules
- **`scopes:` is a ROOT-LEVEL field** (sibling of `apiVersion`, `kind`, `metadata`, `spec`) on `Component` (`dapr.io/v1alpha1`), `Subscription` (`dapr.io/v2alpha1`), `Resiliency` (`dapr.io/v1alpha1`), `HTTPEndpoint` (`dapr.io/v1alpha1`), `MCPServer` (`dapr.io/v1alpha1`), and `WorkflowAccessPolicy` (`dapr.io/v1alpha1`). Root-level `auth:` (`auth.secretStore`) sits at root on `Component`, `Subscription`, and `HTTPEndpoint` (on `MCPServer`, `auth` sits under `spec.endpoint.{streamableHTTP,sse}.auth`). Never indent `scopes:` under `spec:`!
- **`Configuration` (`dapr.io/v1alpha1`)** has **no** `scopes:` field; attach it via `dapr.io/config` pod annotation in Kubernetes or `configFilePath` in `dapr.yaml`. In Kubernetes, mTLS is **enabled by default** via cluster-wide `daprsystem` - omit `spec.mtls` on app-level `Configuration` CRDs (if `spec.mtls` is present in K8s, OpenAPI requires `enabled`, `controlPlaneTrustDomain`, and `sentryAddress`). Prefer `spec.metrics` over legacy `spec.metric`.
- **`Subscription` Version**: Always use `apiVersion: dapr.io/v2alpha1` (`v1alpha1` is deprecated). In CEL routing rules (`spec.routes.rules[].match`), cast numeric JSON fields with `int(event.data.amount)`. For raw payloads, the metadata key is `rawPayload: "true"` (never `isRawPayload`, which `daprd` silently ignores).
- **Azure Container Apps Exception**: Managed Dapr components in Azure Container Apps (`Microsoft.App/managedEnvironments/daprComponents` or `az containerapp env dapr-component set`) use `componentType`, `version`, `metadata`, `secrets`, and `scopes` (NOT `apiVersion: dapr.io/v1alpha1`).

## 4. Workflows, Jobs, Pub/Sub & Actors Pitfalls
- **Workflow Determinism**: Never perform I/O, HTTP calls, `datetime.now()`, `random`, `uuid4()`, `time.sleep()`, threading, or global state mutation inside a workflow orchestrator body. Use workflow context APIs (`current_utc_datetime`, workflow timers, external events) and put all non-deterministic side effects in **idempotent** Activities.
- **Workflow Evolution**: Protect in-flight workflow instances when changing activity order/count using `is_patched` / `IsPatched` or named workflow versioning (`@wfr.versioned_workflow`, `AddDaprWorkflowVersioning`, `AddVersionedWorkflowN`).
- **Actor / Workflow State Store**: Workflows and Actors require **exactly one** state store per app with `actorStateStore: "true"`.
- **Pub/Sub & Outbox Semantics**: Unwrap CloudEvents (`event.get("data")` unless `rawPayload: "true"`). Return `{"status": "SUCCESS"}` on success, `{"status": "RETRY"}` on transient failures, and `{"status": "DROP"}` on permanent poison/schema errors (paired with `deadLetterTopic` + inbound `Resiliency` retry policy). Never swallow exceptions with `SUCCESS`. Remember Transactional Outbox (`outboxPublishPubsub`) **only** publishes events on `execute_state_transaction`, never on `save_state`.
- **Jobs API (`/v1.0/jobs/{name}`)**: Dapr Scheduler invokes `POST /job/{job_name}` at the **root** of your app port - never mount the job callback under an API router prefix like `/api/job/{name}` or `/dapr/job/{name}`, and never invent custom callback URL headers.
- **Actors HTTP Path**: Actor method invocation is `/v1.0/actors/{actorType}/{actorId}/method/{methodName}` (never omit `/method/`). Sidecar health endpoints are `/v1.0/healthz` and `/v1.0/healthz/outbound`.

## 5. Dapr Agents (`dapr-agents` `1.x`, Python 3.11-3.14)
- **Core Classes**: Build agents with `DurableAgent` and host/run them via `AgentRunner` (`runner.serve`, `runner.subscribe`, `runner.workflow`, `runner.run`).
- **Auto-Wired Component Names**: `DurableAgent` auto-discovers `agent-workflow` (`actorStateStore: "true"`), `agent-memory`, `agent-registry` (**must** set `keyPrefix: none` so multi-agent apps share one registry!), `agent-pubsub` (`<name>.topic` + `agents.broadcast`), any `conversation.*` LLM component (`DaprChatClient`), and any `kind: MCPServer` resource (`AgentMCPConfig`).
- **Subagents & Hooks**: When passing a child `DurableAgent` inside `tools=[subagent]`, share one `WorkflowRuntime` and call `subagent.register(runtime)`. In `Hooks`, `before_tool_call` runs inside the deterministic workflow body (supports `RequireApproval` HITL, `Deny`, `Mutate`, `Skip`, `Proceed`), whereas `before_llm_call` / `after_llm_call` run inside the LLM activity (`after_tool_call` is reserved/unimplemented).
- **Agent Safety**: Always set explicit `AgentExecutionConfig(max_iterations=...)`, keep `DurableAgent(name=...)` a constant literal string, enforce tool idempotency, validate outbound URLs/paths against SSRF/path traversal, and sanitize external tool outputs against prompt injection.

## 6. Cloud, Kubernetes & Production Security
- **Secrets**: Never commit plaintext secrets for non-local hosts. Use `secretKeyRef` + `auth.secretStore` in Kubernetes, `envRef` only in local self-hosted dev, and prefer **keyless cloud workload identities** in production:
  - **Azure**: AKS Workload Identity / ACA Managed Identity (`azureClientId` for user-assigned MI; automatic for system-assigned MI + RBAC).
  - **AWS**: EKS Pod Identity (`pods.eks.amazonaws.com`) or IRSA (`eks.amazonaws.com/role-arn`); ECS Fargate Task IAM Role + `--dapr-listen-addresses=127.0.0.1`.
  - **GCP**: GKE Workload Identity Federation (`iam.gke.io/gcp-service-account`); Cloud Run multi-container sidecars with service identity.
- **API Token Auth**: Configure via `DAPR_API_TOKEN` / `APP_API_TOKEN` (or K8s `dapr.io/api-token-secret` / `dapr.io/app-token-secret` annotations) - never via non-existent `Configuration` signingKey fields.
