# Open-Source Dapr Agents Audit Rules (`DAG-*`)

Verified against upstream `github.com/dapr/dapr-agents` (`1.0.0` through `1.1.1+`) and `.NET` `Dapr.AI` + `Dapr.Workflow`.

> **Scoping Note Before Applying `DAG-*` Rules**:
> - **Hosting Mode**: Rules `DAG-HOOK-*`, `DAG-MEM-001/002/008`, and `DAG-ORCH-001/005` apply when `DurableAgent` runs via native `AgentRunner` workflow/pub-sub/multi-agent orchestration. If an application embeds `DurableAgent` or `DaprChatClient` *inside a custom parent Dapr Workflow activity* with `registry=None` and manages state externally, skip native `AgentRunner` registry/hook rules.
> - **Exact `dapr-agents` Feature Version Floors** (verified from `github.com/dapr/dapr-agents` releases):
>   - `>=1.0.0`: `DurableAgent`, `AgentRunner`, `Agents-as-Tools` (`sub.register(runtime)`), `ToolExecutionMode`
>   - `>=1.0.3`: `Hooks` (`before_tool_call`, `before_llm_call`, `after_llm_call`), `RequireApproval` (HITL), `AnthropicChatClient`, `ContextAwareLogger`, `DAPR_GRPC_MAX_INBOUND_MESSAGE_SIZE_BYTES`
>   - `>=1.0.4`: Sidecar `MCPServer` auto-discovery via metadata API + workflow MCP execution (requires Dapr `1.19+` for `kind: MCPServer` CRD)
>   - `>=1.0.6`: Streaming agents, `dapr-agents[drasi]`, `LiteLLM`, `Deny(code, details)`
>   - `>=1.0.7` (`>=1.0.9` for local session resume fix): `ClaudeAgentExecutor` (`dapr-agents[claude]`)
>   - `>=1.1.0`: `AgentMemoryConfig.summarize_on_completion`, named workflow versions, native Dapr `1.19` `dapr[fastapi,workflow]` packaging

## 1. Agent Tools & Security Rules (`DAG-TOOL-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DAG-TOOL-001` | critical | Tool performs non-idempotent side effect (`POST`, DB insert, `publish_event`) without idempotency key | Tool calls execute as at-least-once workflow activities | Include deterministic `idempotency_key` or `tool_call_id` |
| `DAG-TOOL-002` | critical | `@tool` function in `dapr-agents` has no docstring (or 1-word docstring) | Missing docstring raises `ToolError` at import time; vague docstring breaks LLM tool routing | Add clear 1-2 sentence docstring describing what and when |
| `DAG-TOOL-003` | warning | Tool returns unbounded payload (`response.json()`, full DB table, raw HTML) | Stored in workflow state and re-sent to LLM on every subsequent turn | Truncate, summarize, or save in Dapr state store and return key |
| `DAG-TOOL-004` | warning | Swallowed exception (`except Exception: return "..."` / `pass`) inside `@tool` | Hides failures from `dapr-agents` catch-and-return error handling and observability | Let exceptions raise |
| `DAG-TOOL-006` | warning | `@tool` accepts `**kwargs` or untyped args without `args_model=BaseModel` | Weak JSON schema lets malformed LLM tool arguments reach tool body | Define Pydantic `BaseModel` and pass `@tool(args_model=...)` |
| `DAG-TOOL-011` | critical | Outbound HTTP request (`httpx`, `requests`, `urlopen`) built from LLM-supplied URL without host allowlist | Server-Side Request Forgery (SSRF) against internal cluster services or `169.254.169.254` | Enforce host allowlist and block loopback/link-local/RFC1918 IPs |
| `DAG-TOOL-012` | critical | File path (`open`, `Path`, `os.path.join`) built from LLM-supplied arg without root containment check | Path traversal (`../../../etc/passwd`) | `resolved = (ROOT / arg).resolve(); assert resolved.is_relative_to(ROOT)` |
| `DAG-TOOL-013` | warning | External/untrusted content returned raw to LLM without boundary framing or size cap | Indirect prompt injection | Sanitize, truncate, and wrap untrusted text in clear data delimiters |
| `DAG-TOOL-019` | critical | Child `DurableAgent` passed in `tools=[subagent]` without sharing `runtime` AND calling `subagent.register(runtime)` | Lead agent fails at runtime when scheduling unregistered child workflow | Share `runtime = wf.WorkflowRuntime()` and call `subagent.register(runtime)` |

## 2. Lifecycle Hooks Rules (`DAG-HOOK-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DAG-HOOK-001` | critical | Non-deterministic I/O, HTTP, DB, random, or wall-clock calls inside `Hooks(before_tool_call=[...])` | `before_tool_call` runs directly inside the **workflow orchestrator body** - breaks replay determinism! | Keep `before_tool_call` pure/deterministic; move I/O into `before_llm_call` or an Activity |
| `DAG-HOOK-002` | warning | Returning `RequireApproval(...)` from `before_llm_call` or `after_llm_call`, OR registering `after_tool_call` expecting runtime execution | `RequireApproval` is unsupported on LLM hooks, and `after_tool_call` is reserved/undispatched in current `dapr-agents` | Use `RequireApproval` on `before_tool_call` only; move post-tool logic inside the tool or `MCPServer` `afterCallTool` workflow |

## 3. Memory, State & Packaging Rules (`DAG-MEM-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DAG-MEM-001` | critical | `resourcesPath` is set and **zero** state components have `actorStateStore: "true"` | `DurableAgent` workflow engine fails to start | Set `actorStateStore: "true"` on `agent-workflow` |
| `DAG-MEM-002` | critical | `ConversationListMemory` used on `DurableAgent` with no `state=` store and no `agent-workflow` component | In-memory history is lost on pod crash/restart | Wire `state=AgentStateConfig(store=StateStoreService(store_name="agent-workflow"))` |
| `DAG-MEM-008` | critical | Multi-agent `agent-registry` state component omits `keyPrefix: none` | Default `keyPrefix` isolates keys by `appID`, so Coordinator never discovers Specialists! | Add `- name: keyPrefix` with `value: none` on `agent-registry` |
| `DAG-MEM-009` | critical | Two or more state components in scope set `actorStateStore: "true"` | Dapr permits only one actor state store per app; sidecar startup fails | Keep `actorStateStore: "true"` on `agent-workflow` only |
| `DAG-MEM-013` | warning | `DurableAgent(name=...)` uses dynamic runtime value (f-string with env/UUID/time) | Changes workflow registration name (`dapr.agents.<name>.workflow`), stranding in-flight runs | Use a constant string literal for `name=` |
| `DAG-CFG-001` | critical | Passing top-level `DurableAgent(approval=...)` (`TypeError`) or passing both `llm=` and `executor=` (`ValueError`) | `approval` lives on `AgentExecutionConfig`, and `llm` vs `executor` are mutually exclusive | Pass `execution=AgentExecutionConfig(approval=AgentApprovalConfig(...))`, and configure either `llm=` or `executor=`, never both |
| `DAG-MEM-016` | critical | Legacy imports `from dapr_agents import Agent`, `AssistantAgent`, `WorkflowApp`, OR retired PyPI packages `dapr-ext-workflow` / `dapr-ext-fastapi` / `flask-dapr` alongside `dapr>=1.19.0` | Removed/retired APIs fail import or cause duplicate namespace collisions in Dapr 1.19+ *(note: matching `dapr==1.17.x` + `dapr-ext-workflow==1.17.x` is valid on intentionally pinned `1.15-1.18` stacks)* | Use `DurableAgent`, `AgentRunner`, and `"dapr[workflow,fastapi]>=1.19.0"` on Dapr 1.19+ |

## 4. Multi-Agent Orchestration & Observability Rules (`DAG-ORCH-*` & `DAG-OBS-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DAG-ORCH-001` | critical | `AgentPubSubConfig` sets `agent_topic` equal to `broadcast_topic` | Infinite self-trigger pub/sub loop! | Use `<lowercased-name>.topic` for `agent_topic` and `agents.broadcast` for `broadcast_topic` |
| `DAG-ORCH-002` | warning | `DurableAgent` omits explicit `execution=AgentExecutionConfig(max_iterations=...)` | Implicit loop cap (10) may be too low for coordinators or hidden during review | Set `max_iterations` explicitly (e.g. 10 for specialists, 15-25 for coordinators) |
| `DAG-ORCH-005` | critical | Coordinator sets `orchestration_mode=OrchestrationMode.AGENT` (or `RANDOM`/`ROUNDROBIN`) with no `agent-registry` component and no `registry=` | Crashes with `RuntimeError: registry_state must be provided to use agent registry` | Add `agent-registry.yaml` (`keyPrefix: none`) and `registry=AgentRegistryConfig(...)` |
| `DAG-ORCH-007` | critical | Duplicate `appID`, `appPort`, `daprHTTPPort`, `daprGRPCPort`, or `metricsPort` across `dapr.yaml` apps | Port or identity collision prevents multi-agent startup | Assign unique sequential ports per app |
| `DAG-OBS-001` | warning | Missing sidecar tracing `Configuration` (`configFilePath` in `dapr.yaml` or `dapr.io/config` annotation) | Workflow/activity/sidecar spans are invisible | Add `tracing.yaml` pointing at Zipkin or OTLP collector |
| `DAG-OBS-014` | warning | `AgentObservabilityConfig` omits `enabled=True` or `tracing_enabled=True`, or sets `OTEL_TRACES_EXPORTER=otlp` (instead of `otlp_grpc` / `otlp_http` / `zipkin`) | App-level LLM/tool spans stay disabled or fall back to console | Set `enabled=True, tracing_enabled=True` and a valid exporter (`otlp_grpc`, `otlp_http`, `zipkin`) |
| `DAG-OBS-018` | critical | `AgentObservabilityConfig` sets non-console exporter (`zipkin`, `otlp_grpc`, `otlp_http`) with no `endpoint` and no `OTEL_EXPORTER_OTLP_ENDPOINT` | Raises `ValueError` during `DurableAgent` construction | Provide `endpoint="http://localhost:4317"` (or `:9411` for Zipkin) |
