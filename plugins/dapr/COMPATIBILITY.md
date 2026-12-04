# Dapr & Dapr Agents Plugin Compatibility (`v3.4.2`)

This plugin targets **100% open-source CNCF Dapr (`v1.19+`, compatible with `1.15+`)** and **CNCF Dapr Agents (`v1.0.0+`, `v1.1.0+` recommended on Dapr 1.19+)** with zero proprietary vendor lock-in.

---

## 1. Runtime & SDK Version Matrix

| Ecosystem | Recommended Package / Version | Retired / Avoid |
| :--- | :--- | :--- |
| **Dapr Runtime & CLI** | `dapr` CLI & `daprd` **`>= 1.19.0`** (`1.15+` supported) | `dapr init -k` in production (use Helm `dapr/dapr` HA) |
| **Python Microservices & Workflows** | `"dapr[fastapi,workflow,grpc]>=1.19.0"` + optional `"dapr[rag,langgraph,strands,databricks]"` (`python>=3.10`) | Retired standalone `dapr-ext-workflow`, `dapr-ext-fastapi`, `dapr-ext-grpc`, `dapr-ext-langgraph`, `dapr-ext-strands`, `flask-dapr`; hallucinated `dapr.clients.aio` or sync `dapr.clients.DaprClient` inside `async with` (use `dapr.aio.clients.DaprClient` and `dapr.ext.workflow.aio.DaprWorkflowClient`) |
| **Python Dapr Agents** | `dapr-agents>=1.0.0` (`DurableAgent`, `AgentRunner`; `Hooks` `>=1.0.3`; `MCPServer` auto-discovery `>=1.0.4`; `drasi`/streaming `>=1.0.6`; `ClaudeAgentExecutor` `>=1.0.7`; `>=1.1.0` on Dapr 1.19+) | Removed pre-1.0 `AssistantAgent`, `AgentService`, `Agent`, `@task`, `DurableAgent.from_context`, `MCPToolProvider`, `OrchestrationMode.ROUND_ROBIN`; proprietary BUSL-1.1 `diagrid[...]` wrappers |
| **.NET 8 / 9 / 10** | `Dapr.Client`, `Dapr.AspNetCore`, `Dapr.Workflow`, `Dapr.Actors.Next`, `Dapr.Messaging`, `Dapr.Jobs`, `Dapr.AI`, `Dapr.AI.A2A`, `Dapr.BinaryStore`, `Dapr.Vector`, `Dapr.Search`, `Dapr.Testcontainers` **`>= 1.19.1`** (`net10.0+` required in `1.20`) | Proprietary `Diagrid.AI.Microsoft.AgentFramework` |
| **TypeScript / Node.js 20+** | `@dapr/dapr` **`>= 3.19.0`** | Removed `@dapr/durabletask-js` & legacy callback-only SDKs |
| **Go 1.22+** | `github.com/dapr/go-sdk` **`>= v1.13.0`** | - |
| **Java 21+** | `io.dapr.spring:dapr-spring-bom` **`>= 1.19.1`** + `dapr-spring-boot-starter-test` (`@Testcontainers`) | Removed `-4` artifact names (`dapr-spring-boot-4-starter*`, `dapr-spring-6-data`) & Spring Boot 3.x with Dapr 1.19 |
| **Dapr MCP Server** | `ghcr.io/dapr/dapr-mcp-server:latest` / `github.com/dapr/dapr-mcp-server` | - |

---

## 2. Dapr 1.19+ Feature Matrix

| Capability | Minimum Dapr Version | Notes |
| :--- | :--- | :--- |
| Service Invocation, State, Pub/Sub, Secrets, Bindings, Actors | `1.12+` | Prefer `state.postgresql` `v2` & `Subscription` `dapr.io/v2alpha1` |
| Distributed Lock, Configuration, Cryptography | `1.14+` | GA |
| **Jobs / Scheduler** (`/v1.0/jobs/{name}` -> `POST /job/{name}`) | `1.15+` (`overwrite` in `1.16+`) | Raft-backed HA `dapr-scheduler`; prefer over `bindings.cron` |
| **Multi-Application Workflows** (`app_id` / `TargetAppId`) | `1.16+` (`.NET SDK 1.17+`) | Cross-app activities & child workflows; lock down with `kind: WorkflowAccessPolicy` (`1.18+`) |
| **Workflow Versioning & Scaling** (`is_patched` / `IsPatched`, `pull` dispatch, `stateRetentionPolicy`) | `1.17+` (`1.18+` for `WorkflowAccessPolicy`; `1.19+` for `pull` & `is_patched`) | Zero-downtime replay evolution + bounded activity concurrency |
| **Conversation AI (`v1alpha2`)** | `1.16+` (`1.19+` tool calling & PII scrubbing) | Powers `DaprChatClient` and `.NET Dapr.AI` |
| **Sidecar `kind: MCPServer`** | `1.18+` | Declarative `streamableHTTP` / `sse` / `stdio` MCP tool discovery + durable workflow middleware |
| **`BinaryStore`, `Vector`, `Search` & `DurableRAGPipeline`** | `1.19+` (Alpha) | `binarystore.*` (`.WithBinaryStorePayloads` + `PreferReference`), `vector.*`, `search.*`, `dapr[rag]` |
| **HTTP Middleware & Pluggable gRPC Components** | `1.12+` | `middleware.http.*` & Unix socket `/tmp/dapr-components-sockets/*.sock` |

---

## 3. Cloud & Hosting Platform Compatibility

| Platform | Support | Identity Mechanism | Key Guardrail |
| :--- | :--- | :--- | :--- |
| **Kubernetes (Self-Hosted, AKS, EKS, GKE)** | Full | Workload Identity / Pod Identity / IRSA | Helm `--set global.ha.enabled=true` + sidecar CPU/memory limits + Prometheus `PodMonitor` |
| **Azure Container Apps (ACA)** | Full (Managed Dapr) | User-Assigned Managed Identity (`azureClientId`) | Use ACA `componentType` + `secretRef` schema (`minReplicas: 1` for Workflows/Actors/Jobs) |
| **AWS ECS Fargate** | Full (Task Sidecar) | Task IAM Role | Bind `daprd` `--dapr-listen-addresses=127.0.0.1` + AWS Cloud Map |
| **Google Cloud Run (v2)** | Full (Multi-Container) | Service Account Identity | Bind `daprd` `--dapr-listen-addresses=127.0.0.1` + `--min-instances=1` for Workflows/Jobs |
| **Local Development** | Full | `envRef` / local emulators | `dapr run -f dapr.yaml`, `dapr init --slim`, Docker Compose, or .NET Aspire |

---

## 4. Coding Agent Compatibility

| Agent / IDE | Discovery Mechanism Included |
| :--- | :--- |
| **Claude Code** | `.claude-plugin/plugin.json` + root `.claude-plugin/marketplace.json`, 20 `/dapr:*` `commands/`, 11 `agents/`, 11 `skills/`, `hooks/hooks.json` (`PostToolUse` guardrail), `CLAUDE.md` |
| **Google Antigravity** | `plugin.json`, `rules/AGENTS.md`, `skills/*/SKILL.md` |
| **Cursor** | `.cursor-plugin/plugin.json` + root `.cursor-plugin/marketplace.json`, `.cursor/rules/dapr-guidelines.mdc`, `skills/*/SKILL.md` |
| **Gemini CLI** | `gemini-extension.json`, `GEMINI.md`, `skills/*/SKILL.md` |
| **OpenAI Codex CLI** | `AGENTS.md`, `skills/*/SKILL.md`, `skills/dapr-shared/agents/openai.yaml` |
| **GitHub Copilot** | `.github/copilot-instructions.md`, `skills/*/SKILL.md` |
| **Windsurf / Cline / OpenCode / `npx skills`** | `AGENTS.md` + `agentskills.io`-compliant `skills/*/SKILL.md` |
