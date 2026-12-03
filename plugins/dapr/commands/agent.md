---
description: "Build durable open-source AI agents and multi-agent systems with Dapr Agents v1.x (Python) or Dapr.AI (.NET)"
---

# `/dapr:agent` - Open-Source Dapr Agents (v1.x)

Scaffold fault-tolerant, workflow-backed AI agents, tools, MCP integrations, and multi-agent topologies using `skills/dapr-agents/SKILL.md` (100% open-source CNCF `dapr-agents>=1.0.9` & `.NET Dapr.AI` - zero proprietary Diagrid wrappers).

## Architecture & Verified v1.x APIs

1. **Agent Core (`DurableAgent` + `AgentRunner`)**:
   - Pre-1.0 `AssistantAgent`, `AgentService`, `DurableAgent.from_context`, and `MCPToolProvider` **do not exist** in `dapr-agents` 1.x.
   - Always instantiate `DurableAgent(name=..., role=..., goal=..., instructions=[...], llm=..., tools=[...], state=AgentStateConfig(...), memory=AgentMemoryConfig(...), pubsub=AgentPubSubConfig(...), registry=AgentRegistryConfig(...))` and execute/expose it via `AgentRunner()` (`runner.serve(...)`, `runner.subscribe(...)`, `runner.workflow(...)`, or `await runner.run(...)`).
2. **LLM Client**:
   - Prefer `DaprChatClient(component_name="llm-provider")` backed by a Dapr `conversation.*` component (PII scrubbing, caching, secret scoping, zero vendor lock-in), or `OpenAIChatClient` / `ElevenLabsClient`.
3. **Tools, Subagents & MCP**:
   - Decorate tools with `@tool(args_model=MyPydanticSchema)` and rich docstrings; catch expected tool errors and return informative strings instead of crashing the workflow loop.
   - **Agents-as-Tools**: When passing a `DurableAgent` inside `tools=[specialist]`, call `specialist.register(runtime)` on the shared `WorkflowRuntime` so its child workflow is registered!
   - **MCP**: Attach declarative `kind: MCPServer` resources (`daprd` auto-discovers via `/v1.0/metadata`) or connect dynamically with `MCPClient` (`connect_streamable_http` / `connect_sse` / `connect_stdio`).
4. **Deterministic Hooks & HITL**:
   - `Hooks(before_tool_call=[...])` executes inside the **deterministic workflow** and can raise `RequireApproval` for durable human-in-the-loop approval (`raise_workflow_event`).
5. **Multi-Agent Orchestration**:
   - Use `OrchestrationMode.AGENT` (LLM planner), `OrchestrationMode.RANDOM`, or `OrchestrationMode.ROUND_ROBIN`.
   - Shared `agent-registry` state store MUST set `- name: keyPrefix` / `value: none` (`DAG-MEM-008`), and `actorStateStore: "true"` belongs on the workflow state store ONLY (`DAG-MEM-009`).

## Examples

```text
/dapr:agent durable order-copilot --tools "inventory,refund" --hitl
/dapr:agent multi incident-response --agents "triage,k8s-diagnostics,remediation"
/dapr:agent dotnet support-agent
```
