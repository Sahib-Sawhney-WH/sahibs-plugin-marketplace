---
description: "Build durable open-source AI agents and multi-agent systems with Dapr Agents v1.x (Python) or Dapr.AI (.NET)"
---

# `/dapr:agent` - Open-Source Dapr Agents (v1.x)

Scaffold fault-tolerant, workflow-backed AI agents, tools, MCP integrations, and multi-agent topologies using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-agents/SKILL.md` (100% open-source CNCF `dapr-agents` `1.x` & `.NET Dapr.AI` - zero proprietary Diagrid wrappers).

## Architecture & Verified v1.x APIs

1. **Agent Core (`DurableAgent` + `AgentRunner`)**:
   - Pre-1.0 `Agent`, `AssistantAgent`, `AgentService`, `WorkflowApp`, `@task`, `@activity(agent=...)`, `DurableAgent.from_context`, and `MCPToolProvider` **do not exist** in `dapr-agents` 1.x.
   - Instantiate `DurableAgent(name=..., role=..., goal=..., instructions=[...], llm=..., tools=[...], state=AgentStateConfig(...), memory=AgentMemoryConfig(...), pubsub=AgentPubSubConfig(...), registry=AgentRegistryConfig(...))` and host via `AgentRunner()` (`runner.serve(...)`, `runner.subscribe(...)`, `runner.workflow(...)`, `await runner.run(...)`, or `runner.run_stream(...)`). Note `runner.serve(agent)` mounts `/agent/run`, `/agent/run/stream`, `/agent/run/input`, `/agent/instances/{id}`, and `/hitl/approvals`, and requires passing `app=FastAPI()` if you need `/healthz`.
2. **LLM Client**:
   - Prefer `DaprChatClient(component_name="llm-provider")` backed by a Dapr `conversation.*` component (PII scrubbing, caching, secret scoping, zero vendor lock-in), or `OpenAIChatClient` / `AnthropicChatClient` / `LiteLLMChatClient` / `ElevenLabsSpeechClient`, or `ClaudeAgentExecutor` (`dapr-agents[claude]`).
3. **Tools, Workflows-with-Agents & MCP**:
   - Decorate tools with `@tool(args_model=MyPydanticSchema)` and docstrings (`ToolError` at import time if docstring is missing!).
   - **Workflows + Agents**: Orchestrate `DurableAgent` workers from `@wfr.workflow` via `yield call_agent(ctx, name, input={"task": ...}, app_id="...")`, run structured Pydantic LLM calls inside `@wfr.activity`, pass in-process subagents via `sub.register(runtime)` + `tools=[sub]`, expose cross-app agents via `agent_to_tool(...)`, or plug `DaprCheckpointer` (`dapr[langgraph]`) / `DaprSessionManager` (`dapr[strands]`) into existing graphs.
   - **MCP**: Attach declarative `kind: MCPServer` resources (auto-discovered by `DurableAgent`) or curate subsets via `from dapr.ext.workflow import DaprMCPClient` + `mcp_tool_def_to_workflow_tool` (`dapr_agents.tool.mcp.MCPClient` is deprecated).
4. **Deterministic Hooks & HITL**:
   - `Hooks(before_tool_call=[...])` executes inside the **deterministic workflow** and can return `RequireApproval(timeout_seconds=..., instructions=...)` (paired with `AgentExecutionConfig(approval=AgentApprovalConfig(...))` and answered via `POST /hitl/approvals/{id}/respond` or sidecar `raiseEvent/approval_response_{id}`).
5. **Multi-Agent Orchestration**:
   - Use `OrchestrationMode.AGENT` (LLM planner), `OrchestrationMode.RANDOM`, or `OrchestrationMode.ROUNDROBIN`.
   - Shared `agent-registry` state store MUST set `- name: keyPrefix` / `value: none` (`DAG-MEM-008`), and `actorStateStore: "true"` belongs on the workflow state store ONLY (`DAG-MEM-009`).

## Examples

```text
/dapr:agent durable order-copilot --tools "inventory,refund" --hitl
/dapr:agent multi incident-response --agents "triage,k8s-diagnostics,remediation"
/dapr:agent dotnet support-agent
```
