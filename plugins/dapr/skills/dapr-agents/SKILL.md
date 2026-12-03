---
name: dapr-agents
description: Scaffolds and builds 100% open-source durable AI agents and multi-agent systems with CNCF dapr-agents in Python or Dapr.AI plus Dapr.Workflow in .NET. Use when creating DurableAgent services, multi-agent orchestrators, MCP-connected agents, HITL tool approvals, or LLM workflows.
---

# Open-Source Dapr Agents (`dapr-agents` v1.x & `.NET` `Dapr.AI`)

Builds resilient, crash-recoverable single-agent and multi-agent AI systems using **100% open-source CNCF `dapr-agents` (`>=1.0.0`, `>=1.1.0` recommended on Dapr 1.19+, Apache-2.0)** in Python or **`Dapr.AI` + `Dapr.AI.Microsoft.Extensions` + `Dapr.Workflow`** in .NET - with zero proprietary wrappers or vendor lock-in.

## Execution Workflow

1. **Clarify Agent Architecture** - Confirm (asking concisely if unspecified):
   - **Language**: Python (`dapr-agents` `1.x`, native Dapr Agents framework) or .NET (`Dapr.AI` `IChatClient` + `Dapr.Workflow`).
   - **Topology & Runner Mode**:
     - Single `DurableAgent` (`runner.serve` HTTP REST, `runner.subscribe` ambient Pub/Sub, `runner.workflow` worker, or `runner.run` CLI/deep-agent)
     - Single-process Hierarchical Team (**Agents-as-Tools**: `tools=[researcher]` sharing one `WorkflowRuntime`)
     - Distributed Multi-Agent Team (**Coordinator + Specialists** via `OrchestrationMode.AGENT` + `agent-registry` child workflows, or deterministic `@wfr.workflow` calling `call_agent(ctx, ...)`)
   - **LLM Provider**: Dapr Conversation component (`llm-provider.yaml`: Ollama locally, OpenAI, Anthropic, Google AI, AWS Bedrock, Azure OpenAI) - swappable via YAML without code edits!
   - **Tools, MCP & Governance**: Custom `@tool(args_model=...)` functions, sidecar `kind: MCPServer` auto-discovery / `MCPClient`, and Human-in-the-Loop (`RequireApproval`) hooks.
2. **Load Focused References**:
   - `DurableAgent`, `AgentRunner` modes, `pyproject.toml`, crash-resume deep agents -> [`references/durable-agent-and-runners.md`](./references/durable-agent-and-runners.md)
   - Complete `AgentRunner().serve(...)` HTTP/HITL routes, all 5 Durable Workflows + Agents patterns (`call_agent`, typed LLM `@wfr.activity`, `agent_to_tool`, `@message_router`, `drasi_trigger`), `dapr[langgraph]` & `dapr[strands]` -> [`references/workflows-with-agents-and-http-api.md`](./references/workflows-with-agents-and-http-api.md)
   - `@tool`, Agents-as-Tools, `Hooks` & HITL `RequireApproval`, `MCPServer` & `DaprMCPClient` -> [`references/tools-hooks-and-mcp.md`](./references/tools-hooks-and-mcp.md)
   - Multi-agent coordinator/specialists, workflow patterns, memory, hot-reload, extensions -> [`references/multi-agent-and-memory.md`](./references/multi-agent-and-memory.md)
   - `ClaudeAgentExecutor` (`dapr-agents[claude]`), Durable Deep Agents (crash-and-resume), and all `dapr_agents.llm` clients -> [`references/executors-deep-agents-and-llms.md`](./references/executors-deep-agents-and-llms.md)
   - Open-source observability (Zipkin/Jaeger/Prometheus) & .NET `Dapr.AI` durable agents -> [`references/observability-and-dotnet.md`](./references/observability-and-dotnet.md)
   - Component YAMLs (`conversation.*`, `MCPServer`, `agent-registry`) -> [`../dapr-shared/component-templates/conversation-and-mcp.md`](../dapr-shared/component-templates/conversation-and-mcp.md) and [`../dapr-shared/component-templates/statestores.md`](../dapr-shared/component-templates/statestores.md)
3. **Scaffold & Verify** - Create the project, `dapr.yaml`, `resources/*.yaml`, run `uv venv && uv sync && uv run python -m compileall -q .` (or `dotnet build`), and verify clean compilation.

## Critical `dapr-agents` Invariants (Verified Against Upstream `dapr/dapr-agents`)

1. **Use `DurableAgent` + `AgentRunner`**: Legacy `Agent`, `AssistantAgent`, and `WorkflowApp` are retired from top-level `dapr_agents`. Every configuration knob on `DurableAgent` is passed via `*Config` dataclasses (`AgentStateConfig`, `AgentExecutionConfig`, `AgentPubSubConfig`, `AgentRegistryConfig`, `AgentMCPConfig`, `AgentObservabilityConfig`).
2. **Auto-Wired Component Names**: `DurableAgent` auto-discovers exact component names when omitted: `agent-workflow` (`actorStateStore: "true"`), `agent-memory`, `agent-registry` (**must** set `keyPrefix: none`!), `agent-pubsub`, any `conversation.*` component, and any `kind: MCPServer` resource.
3. **Subagent Registration**: When passing a child `DurableAgent` in `tools=[subagent]`, pass the shared `runtime=runtime` to both agents AND call `subagent.register(runtime)`!
4. **Hook Determinism**: `Hooks(before_tool_call=[...])` runs inside the deterministic workflow body (never do I/O there; `RequireApproval` is supported here). `before_llm_call` / `after_llm_call` run inside the LLM activity (I/O allowed; `RequireApproval` not supported). `after_tool_call` is reserved/unimplemented.
5. **Memory Scope**: Built-in `ConversationDaprStateMemory` is keyed per workflow instance (`{agent}:_memory_{instance_id}`). For cross-run memory or long research notes, read/write a dedicated Dapr state store via `@tool` functions or `DaprSessionStore`.
