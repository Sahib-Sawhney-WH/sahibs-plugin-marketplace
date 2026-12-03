# Dapr & Dapr Agents Master Plugin (`v3.3.0`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**100% Open-Source CNCF Dapr (`v1.19+`) & Dapr Agents (`v1.x`)** plugin for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, GitHub Copilot, Windsurf, Cline, and OpenCode**.

Covers polyglot microservices (**Python, .NET, TypeScript, Go, Java** + **Testcontainers**), deterministic & **Multi-Application Dapr Workflows**, durable **Dapr Agents** (including **`ClaudeAgentExecutor`**, **Durable Deep Agents**, and **Drasi**), **Model Context Protocol (`MCPServer` & `dapr-mcp-server`)**, **HTTP Middleware**, **Pluggable gRPC Components**, **Real-Time `PostToolUse` YAML + AST Code Guardrails**, **OpenTelemetry/Prometheus SRE Alerts**, **`docs.dapr.io` SVG/PNG Architecture Diagrams**, and keyless deployments to **Kubernetes (Helm HA), Azure Container Apps, AKS, AWS EKS, AWS ECS Fargate, GCP GKE, Google Cloud Run, and Docker Compose** - with zero proprietary vendor lock-in.

---

## Installation Across Coding Agents

### Claude Code (Marketplace)
```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install dapr
```

### Universal Skills CLI (Claude Code, Cursor, Codex, Antigravity, Windsurf, Cline, Copilot, OpenCode)
```bash
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/dapr
```

### Cursor Marketplace / Gemini CLI
- **Cursor**: Add `Sahib-Sawhney-WH/sahibs-plugin-marketplace` via `.cursor-plugin/marketplace.json`.
- **Gemini CLI**: `gemini extensions install https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace --path plugins/dapr`

---

## What's Inside (`v3.3.0`)

### 1. 10 Modular Skills (`skills/`)

| Skill | Purpose |
| :--- | :--- |
| `dapr-cli-and-local-dev` | Dapr CLI setup, `dapr init` vs `--slim`, `dapr.yaml` Multi-App Run, Docker Compose sidecars, .NET Aspire, `dapr dashboard`, and `scripts/check_dapr_env.py` |
| `dapr-building-blocks` | State, Pub/Sub (`Subscription` v2alpha1 + Outbox), Service Invocation, `HTTPEndpoint`, Jobs (`/v1.0/jobs`), Virtual Actors, Secrets, Configuration, Lock, Crypto, Conversation AI (`v1alpha2`), HTTP Middleware, Bindings, Pluggable gRPC Components, and **offline replay + Testcontainers harnesses** across Python, .NET, TS, Go, and Java |
| `dapr-workflows` | Task chaining, fan-out/fan-in, Saga compensation, HITL external events (`timeout=timedelta`), replay determinism, `is_patched`/`IsPatched` zero-downtime versioning, `dispatchMode: pull`, **Multi-Application Polyglot Workflows** (`app_id` / `TargetAppId` + `WorkflowAccessPolicy`), and diagram/BPMN-to-workflow conversion |
| `dapr-agents` | Open-source `dapr-agents` (`>=1.0.0`, `>=1.1.0` on Dapr 1.19+): `DurableAgent`, `AgentRunner` (`serve`/`subscribe`/`workflow`/`run`/`run_stream`), **`ClaudeAgentExecutor` (`dapr-agents[claude]`)**, **Durable Deep Agents** (crash-and-resume), `@tool(args_model=...)`, subagents (`sub.register(runtime)`), deterministic `Hooks` (`>=1.0.3`) + `RequireApproval`, `MCPServer`/`MCPClient`, `OrchestrationMode`, `agent-registry` (`keyPrefix: none`), hot-reload, Drasi, full `dapr_agents.llm` client matrix, OTel/Zipkin, plus `.NET Dapr.AI` |
| `dapr-cloud-and-kubernetes` | Production Kubernetes (Helm HA, 65 pod annotations, Helm `values.yaml` wiring, graceful shutdown, KEDA, Dapr Shared), Azure Container Apps (`daprComponents` schema + Managed Identity), AKS, AWS EKS (Pod Identity/IRSA), AWS ECS Fargate sidecars, GCP GKE, Google Cloud Run multi-container sidecars, and **OpenTelemetry Collector + Prometheus `PodMonitor` + `PrometheusRule` SRE Alerts** |
| `dapr-migrate` | Phased read-only legacy codebase discovery, Migration Assessment Report approval gate, and incremental per-site migration |
| `dapr-review-and-validate` | Static code & CRD audit (`DCRD`, `DK8S`, `DHELM`, `DACA`, `DSEC`, `DMW`, `DWF`, `DPS`, `DAG`, `DPKG`, `DPY`) + automated YAML/Helm validator (`scripts/validate_dapr.py`), cross-file AST/polyglot code validator (`scripts/validate_dapr_code.py`), & manifest generator (`scripts/generate_resource.py`) |
| `dapr-mcp` | Official `ghcr.io/dapr/dapr-mcp-server` live cluster/sidecar MCP setup + sidecar `kind: MCPServer` (`dapr.io/v1alpha1`) |
| `dapr-diagrams` | Bundled Apache-2.0 `docs.dapr.io` Node SVG/PNG diagram engine (light + dark themes, 95+ brand/API icons) + Mermaid fallback |
| `dapr-shared` | Go-source-verified schemas for all 7 Dapr CRDs, version pins, 6 component-template catalogs, 85+ `daprd` error codes, and audit report formatting |

### 2. 16 Slash Commands (`commands/`)

| Command | Description |
| :--- | :--- |
| `/dapr:init` | Scaffold a Dapr 1.19+ microservice, workflow, actor, or agent across Python, .NET, TS, Go, or Java |
| `/dapr:project` | Scaffold a multi-service monorepo with collision-free `dapr.yaml` and shared resources |
| `/dapr:run` | Validate local setup and run `dapr run` or `dapr run -f .` |
| `/dapr:component` | Generate & validate Dapr CRDs or Azure Container Apps `daprComponents` |
| `/dapr:workflow` | Scaffold deterministic or Multi-App Dapr Workflows (Saga, fan-out, HITL, `is_patched`, or from diagram/BPMN) |
| `/dapr:agent` | Build `dapr-agents` v1.x `DurableAgent` + `AgentRunner`, `ClaudeAgentExecutor`, Deep Agents, HITL hooks, MCP, or multi-agent swarms |
| `/dapr:middleware` | Configure and order `middleware.http.*` security pipelines (OIDC/Bearer, OAuth2, OPA Rego, Rate Limit, WASM) |
| `/dapr:resiliency` | Analyze or apply `kind: Resiliency` retries, timeouts, and circuit breakers |
| `/dapr:security` | Run `validate_dapr.py` + `validate_dapr_code.py` + `dependency-analyzer.py` + static code review |
| `/dapr:deploy` | Deploy to Kubernetes, Azure Container Apps, AKS, AWS EKS, AWS ECS Fargate, GCP GKE, Cloud Run, or Compose |
| `/dapr:migrate` | Assess and incrementally migrate legacy apps/agents to Dapr 1.19+ |
| `/dapr:diagram` | Render `docs.dapr.io`-style SVG/PNG architecture diagrams or Mermaid diagrams |
| `/dapr:status` | Inspect Dapr CLI/runtime, components, Kubernetes control plane, and cloud CLI auth |
| `/dapr:logs` | Stream and diagnose `daprd` & app logs with automatic `ERR_*` lookup |
| `/dapr:test` | Run unit mocks, ephemeral Dapr Testcontainers integration tests, and manifest validation tests |
| `/dapr:cicd` | Generate GitHub Actions or Azure DevOps pipelines with OIDC auth and `validate_dapr.py` gates |

### 3. 11 Expert Subagents (`agents/`)

`dapr-architect`, `microservices-expert`, `workflow-expert`, `ai-agent-expert`, `cloud-deployer`, `azure-deployer`, `config-specialist`, `middleware-expert`, `pluggable-component-dev`, `multi-service-expert`, and `dapr-debugger`.

### 4. Real-Time `PostToolUse` Guardrail Hook (`hooks/`)

- **`hooks/hooks.json` + `hooks/post-edit-guardrail.mjs`** - Automatically runs after `Write`, `Edit`, and `MultiEdit` in Claude Code. Non-Dapr files fast-exit in `<5ms`; edited Dapr YAML/JSON manifests run `validate_dapr.py` and edited Dapr/Workflow/Agent code runs `validate_dapr_code.py`, injecting immediate `additionalContext` fixes whenever a schema, security, or replay-determinism issue is introduced.

### 5. Utility & Cloud Verification Scripts (`scripts/`)

- `scripts/validate-plugin.mjs` - Validates cross-agent manifests, version parity, `agentskills.io` frontmatter, description budget, commands/agents/hooks schemas, relative links, and open-source purity.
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

# 4. Run full 61-test Pytest suite (YAML, Helm, cross-file AST, Middleware, Bindings, Agents & PostToolUse Hook)
python -m pytest tests
```

See [COMPATIBILITY.md](./COMPATIBILITY.md) and [CONTRIBUTING.md](./CONTRIBUTING.md) for version matrices and contribution guidelines.
