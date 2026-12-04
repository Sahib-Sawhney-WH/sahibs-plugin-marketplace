# Dapr & Dapr Agents Master Plugin (`v3.4.2`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**100% Open-Source CNCF Dapr (`v1.19+`) & Dapr Agents (`v1.x`)** plugin for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, GitHub Copilot, Windsurf, Cline, and OpenCode**.

Covers **Multi-Cloud Solution & Integration Planning** (`Azure ACA/AKS`, `AWS EKS/ECS`, `GCP GKE/Cloud Run`, `Multi-Cloud`, SaaS/Webhooks/CDC/Drasi), **Dapr `1.15-1.18` -> `1.19+` Automated Upgrade Readiness**, polyglot microservices (**Python, .NET, TypeScript, Go, Java** + **Testcontainers**), Dapr 1.19 **`BinaryStore`, `Vector`, `Search`, and `DurableRAGPipeline`**, deterministic & **Multi-Application Dapr Workflows**, durable **Dapr Agents** (including **`AgentRunner().serve(...)` 9-endpoint HTTP + `/hitl/approvals` APIs**, **Durable Workflows + Agents via `call_agent`**, **`ClaudeAgentExecutor`**, **Durable Deep Agents**, **`dapr[langgraph]` / `dapr[strands]`**, and **Drasi**), **Model Context Protocol (`MCPServer` & `dapr-mcp-server`)**, **HTTP Middleware**, **Pluggable gRPC Components**, **Real-Time `PostToolUse` YAML + AST Code Guardrails**, **OpenTelemetry/Prometheus SRE Alerts**, and **`docs.dapr.io` SVG/PNG Architecture Diagrams** - with zero proprietary vendor lock-in.

---

## Installation Across Coding Agents

### Claude Code (Marketplace)
```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install dapr@sahibs-plugin-marketplace
```

### Universal Skills CLI (Claude Code, Cursor, Codex, Antigravity, Windsurf, Cline, Copilot, OpenCode)
```bash
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/dapr
```

### Cursor Marketplace / Gemini CLI
- **Cursor**: Add `Sahib-Sawhney-WH/sahibs-plugin-marketplace` via `.cursor-plugin/marketplace.json`.
- **Gemini CLI**: `gemini extensions install https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace --path plugins/dapr`

---

## What's Inside (`v3.4.2`)

### 1. 11 Modular Skills (`skills/`)

| Skill | Purpose |
| :--- | :--- |
| `dapr-cli-and-local-dev` | Dapr CLI setup, `dapr init` vs `--slim`, `dapr.yaml` Multi-App Run, Docker Compose sidecars, .NET Aspire, `dapr dashboard`, and `scripts/check_dapr_env.py` |
| `dapr-building-blocks` | State, Pub/Sub (`Subscription` v2alpha1 + Outbox), Service Invocation, `HTTPEndpoint`, Jobs (`/v1.0/jobs`), Virtual Actors (`.NET Dapr.Actors.Next`), Secrets, Configuration, Lock, Crypto, Conversation AI (`v1alpha2`), **Dapr 1.19 `BinaryStore` (`.WithBinaryStorePayloads`), `Vector`, `Search`, `dapr[rag]` `DurableRAGPipeline`, `dapr[databricks]`**, HTTP Middleware, Bindings, Pluggable gRPC Components, and **offline replay + Testcontainers harnesses (`DaprHarnessBuilder`, `dapr-spring-boot-starter-test`)** across Python, .NET, TS, Go, and Java |
| `dapr-workflows` | Task chaining, fan-out/fan-in, Saga compensation, HITL external events (`timeout=timedelta`), replay determinism, `is_patched`/`IsPatched` zero-downtime versioning, `dispatchMode: pull`, **Multi-Application Polyglot Workflows** (`app_id` / `TargetAppId` + Dapr `1.18+` `WorkflowAccessPolicy`), and diagram/BPMN-to-workflow conversion |
| `dapr-agents` | Open-source `dapr-agents` (`>=1.0.0`, `>=1.1.0` on Dapr 1.19+): `DurableAgent`, `AgentRunner().serve(...)` **9-endpoint HTTP + `/hitl/approvals` APIs**, **5 Durable Workflows + Agents patterns (`call_agent`, `agent_to_tool`, `@message_router`, `drasi_trigger`)**, **`ClaudeAgentExecutor` (`dapr-agents[claude]`)**, **Durable Deep Agents**, **`dapr[langgraph]` (`DaprCheckpointer`) & `dapr[strands]` (`DaprSessionManager`)**, `@tool(args_model=...)`, subagents (`sub.register(runtime)`), deterministic `Hooks` (`>=1.0.3`) + `RequireApproval`, `MCPServer`, `OrchestrationMode`, `agent-registry` (`keyPrefix: none`), OTel/Zipkin, plus `.NET Dapr.AI` & `Dapr.AI.A2A` |
| `dapr-solution-planner` | **Multi-Cloud Solution & Integration Planner**: maps workload requirements to compute targets (`ACA` vs `AKS`, `EKS` vs `ECS Fargate`, `GKE` vs `Cloud Run`, OpenShift, Multi-Cloud), managed cloud backing services, state-store feature trade-offs, keyless IAM roles, enterprise SaaS/webhook/CDC/Drasi integrations, and starter manifests via `scripts/plan_dapr_solution.py` |
| `dapr-cloud-and-kubernetes` | Production Kubernetes (Helm HA, 65 pod annotations, Helm `values.yaml` wiring, graceful shutdown, KEDA, Dapr Shared), Azure Container Apps (`daprComponents` schema + Managed Identity), AKS, AWS EKS (Pod Identity/IRSA), AWS ECS Fargate sidecars, GCP GKE, Google Cloud Run multi-container sidecars, and **OpenTelemetry Collector + Dapr 1.19 workflow latency buckets + Prometheus `PodMonitor` + `PrometheusRule` SRE Alerts** |
| `dapr-migrate` | Phased read-only legacy codebase discovery, Migration Assessment Report approval gate, and incremental per-site migration |
| `dapr-review-and-validate` | Static code & CRD audit (`DCRD`, `DK8S`, `DHELM`, `DACA`, `DSEC`, `DMW`, `DWF`, `DPS`, `DAG`, `DPKG`, `DPY`) + automated YAML/Helm validator (`scripts/validate_dapr.py`), cross-file AST/polyglot code validator (`scripts/validate_dapr_code.py`), & 18-template manifest generator (`scripts/generate_resource.py`) |
| `dapr-mcp` | Official `ghcr.io/dapr/dapr-mcp-server` live cluster/sidecar MCP setup (`stdio` + Streamable HTTP `--http=`) + sidecar `kind: MCPServer` (`dapr.io/v1alpha1`, Dapr `1.18+`) |
| `dapr-diagrams` | Bundled Apache-2.0 `docs.dapr.io` Node SVG/PNG diagram engine (light + dark themes, 95+ brand/API icons) + Mermaid fallback |
| `dapr-shared` | Go-source-verified schemas for all 7 Dapr CRDs, version pins, 7 component-template catalogs, 85+ `daprd` error codes, and audit report formatting |

### 2. 20 Slash Commands (`commands/`)

| Command | Description |
| :--- | :--- |
| `/dapr:plan` | Design a multi-cloud or cloud-specific Dapr architecture, component matrix, keyless IAM table, and validated starter manifests (`plan_dapr_solution.py`) |
| `/dapr:init` | Scaffold a Dapr 1.19+ microservice, workflow, actor, or agent across Python, .NET, TS, Go, or Java |
| `/dapr:project` | Scaffold a multi-service monorepo with collision-free `dapr.yaml` and shared resources |
| `/dapr:run` | Validate local setup and run `dapr run` or `dapr run -f .` |
| `/dapr:component` | Generate & validate Dapr CRDs (incl. `1.18+` `MCPServer`/`WorkflowAccessPolicy` & `1.19+` `BinaryStore`/`Vector`/`Search`) or Azure Container Apps `daprComponents` |
| `/dapr:workflow` | Scaffold deterministic or Multi-App Dapr Workflows (Saga, fan-out, HITL, `is_patched`, or from diagram/BPMN) |
| `/dapr:agent` | Build `dapr-agents` v1.x `DurableAgent` + `AgentRunner` HTTP/HITL APIs, `call_agent` workflows, `ClaudeAgentExecutor`, Deep Agents, MCP, or swarms |
| `/dapr:mcp` | Configure `ghcr.io/dapr/dapr-mcp-server` (`stdio` or `--http=`) or scaffold `kind: MCPServer` with durable workflow middleware |
| `/dapr:observability` | Scaffold OpenTelemetry Collector tracing, Dapr 1.19 workflow latency buckets, OpenInference agent spans, `PodMonitor`s, and `PrometheusRule` alerts |
| `/dapr:middleware` | Configure and order `middleware.http.*` security pipelines (OIDC/Bearer, OAuth2, OPA Rego, Rate Limit, WASM) |
| `/dapr:resiliency` | Analyze or apply `kind: Resiliency` retries, timeouts, and circuit breakers |
| `/dapr:security` | Run `validate_dapr.py` + `validate_dapr_code.py` + `dependency-analyzer.py` + static code review |
| `/dapr:deploy` | Deploy to Kubernetes, Azure Container Apps, AKS, AWS EKS, AWS ECS Fargate, GCP GKE, Cloud Run, or Compose |
| `/dapr:upgrade` | Scan a Dapr `1.15-1.18` codebase for `1.19+` SDK/runtime breaking changes (`check_upgrade_readiness.py`) and generate a zero-downtime K8s CRD/Helm upgrade runbook |
| `/dapr:migrate` | Assess and incrementally migrate legacy apps/agents to Dapr 1.19+ |
| `/dapr:diagram` | Render `docs.dapr.io`-style SVG/PNG architecture diagrams or Mermaid diagrams |
| `/dapr:status` | Inspect Dapr CLI/runtime, components, Kubernetes control plane, and cloud CLI auth |
| `/dapr:logs` | Stream and diagnose `daprd` & app logs with automatic `ERR_*` lookup |
| `/dapr:test` | Run offline workflow replay harnesses, ephemeral Dapr Testcontainers (`DaprHarnessBuilder` / `@Testcontainers`), and manifest validation tests |
| `/dapr:cicd` | Generate GitHub Actions or Azure DevOps pipelines with OIDC auth and `validate_dapr.py` gates |

### 3. 11 Expert Subagents (`agents/`)

`dapr-architect`, `microservices-expert`, `workflow-expert`, `ai-agent-expert`, `cloud-deployer`, `azure-deployer`, `config-specialist`, `middleware-expert`, `pluggable-component-dev`, `multi-service-expert`, and `dapr-debugger`.

### 4. Real-Time `PostToolUse` Guardrail Hook (`hooks/`)

- **`hooks/hooks.json` + `hooks/post-edit-guardrail.mjs`** - Automatically runs after `Write`, `Edit`, and `MultiEdit` in Claude Code. Non-Dapr files fast-exit in `<5ms`; edited Dapr YAML/JSON manifests run `validate_dapr.py` and edited Dapr/Workflow/Agent code runs `validate_dapr_code.py`, injecting immediate `additionalContext` fixes whenever a schema, security, or replay-determinism issue is introduced.

### 5. Utility & Cloud Verification Scripts (`scripts/`)

- `scripts/validate-plugin.mjs` - Validates cross-agent manifests, version parity, `agentskills.io` frontmatter, description budget, commands/agents/hooks schemas, relative links, and open-source purity.
- `scripts/check_upgrade_readiness.py` - Automated Dapr `1.15-1.18` -> `1.19+` SDK/runtime breaking-change scanner + Kubernetes CRD/Helm upgrade runbook generator.
- `skills/dapr-solution-planner/scripts/plan_dapr_solution.py` - Multi-cloud Dapr solution architect CLI & validated starter-manifest emitter.
- `scripts/dependency-analyzer.py` - Cross-file component `scopes:`, `auth.secretStore`, and cycle analyzer.
- `scripts/check-azure-auth.py`, `scripts/check-aws-auth.py`, `scripts/check-gcp-auth.py` - Pre-deployment cloud CLI & IAM readiness validators.

---

## Verification & Self-Tests

```bash
# 1. Validate plugin manifests, version parity, skills frontmatter, budgets, links, commands, agents & hooks
node scripts/validate-plugin.mjs

# 2. Run built-in Dapr CRD / K8s / ACA / Security / Middleware validator self-test
python skills/dapr-review-and-validate/scripts/validate_dapr.py --self-test

# 3. Run built-in AST & polyglot application-code determinism / SDK validator self-test
python skills/dapr-review-and-validate/scripts/validate_dapr_code.py --self-test

# 4. Run multi-cloud solution planner, Dapr 1.19 upgrade readiness & cross-file dependency analyzer self-tests
python skills/dapr-solution-planner/scripts/plan_dapr_solution.py --self-test
python scripts/check_upgrade_readiness.py --self-test
python scripts/dependency-analyzer.py --self-test

# 5. Run full 85-test Pytest suite (YAML, Helm, cross-file AST, Planner, Upgrade Scanner, Dependency Analyzer, Agents & PostToolUse Hook)
python -m pytest tests
```

See [COMPATIBILITY.md](./COMPATIBILITY.md) and [CONTRIBUTING.md](./CONTRIBUTING.md) for version matrices and contribution guidelines.
