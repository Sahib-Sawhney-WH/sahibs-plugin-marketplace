# Tools, Agents-as-Tools, Hooks (HITL) & MCP Integration (`dapr-agents`)

## 1. Authoring Safe, Idempotent `@tool` Functions

Every `@tool` runs as an **at-least-once** Dapr Workflow activity. Follow these five rules:
1. Always validate inputs with a Pydantic `BaseModel` (`@tool(args_model=...)`) and `Field(description=...)`.
2. Always include a clear docstring - `dapr_agents.tool` raises `ToolError` at import time if a docstring is missing!
3. Pass an `idempotency_key` on any mutating external call (`POST`, DB insert, `publish_event`).
4. Bound return payload size (truncate/summarize or store large blobs in a Dapr state store and return the key - every tool output stays in workflow history and LLM context!).
5. Guard outbound URLs against SSRF (host allowlist; block `169.254.169.254` & loopback) and file paths against traversal (`Path.resolve().is_relative_to(ROOT)`). Let transient exceptions raise so Dapr retries or reports them to the LLM - never write `except Exception: pass`!

```python
import logging
from pydantic import BaseModel, Field
from dapr_agents import tool

logger = logging.getLogger(__name__)


class WeatherQuery(BaseModel):
    city: str = Field(description="City name, e.g. 'Seattle' or 'Tokyo'")
    units: str = Field(default="celsius", description="'celsius' or 'fahrenheit'")


@tool(args_model=WeatherQuery)
def get_weather(city: str, units: str = "celsius") -> dict[str, str]:
    """Fetch current weather conditions for a city when the user asks about weather."""
    logger.info(f"Looking up weather for {city} ({units})")
    return {"city": city, "temperature": "18", "units": units, "condition": "partly cloudy"}
```

---

## 2. Hierarchical Agents-as-Tools (Single-Process Child Workflows!)

Pass a specialist `DurableAgent` directly inside a lead agent's `tools=[...]` list! Both agents share one `wf.WorkflowRuntime()`, and calling the tool executes the specialist as a durable child workflow:

```python
import dapr.ext.workflow as wf
from dapr_agents import DurableAgent

runtime = wf.WorkflowRuntime()

researcher = DurableAgent(
    name="researcher",
    role="Focused Technical Researcher",
    goal="Answer one targeted research question concisely.",
    instructions=["Answer in under 150 words using verified facts."],
    runtime=runtime,
)
researcher.register(runtime)  # REQUIRED so child workflow is registered on the shared runtime!

lead = DurableAgent(
    name="lead",
    role="Research Lead",
    goal="Decompose topics into questions, delegate to researcher, and synthesize a brief.",
    instructions=["Delegate each sub-question to the researcher tool before summarizing."],
    tools=[researcher],
    runtime=runtime,
)
```

---

## 3. Lifecycle `Hooks` & Human-in-the-Loop (`RequireApproval`)

Verified against `dapr_agents/hooks.py` (available in `dapr-agents>=1.0.3`):
- **`before_tool_call`**: Executes in the **workflow orchestrator body** -> **MUST be deterministic** (no network/disk/random/clock calls!). Supports `Proceed()`, `Skip(result=...)`, `Mutate(payload=...)` (replaces tool args), `Deny(reason=...)`, and **`RequireApproval(...)`** (pauses workflow Durably until human responds or `timeout_seconds` expires!).
- **`before_llm_call` / `after_llm_call`**: Execute inside the **`call_llm` activity** -> non-deterministic work (e.g. RAG retrieval) is safe because activity output is recorded! (`RequireApproval` is NOT supported on LLM hooks.)
- **`after_tool_call`**: Reserved slot - not dispatched in current releases; do not put logic there.

```python
from dapr_agents import AgentApprovalConfig, AgentExecutionConfig, DurableAgent
from dapr_agents.hooks import Deny, HookDecision, Hooks, Proceed, RequireApproval, ToolHookContext

DESTRUCTIVE_TOOLS = {"delete_cluster", "refund_payment"}


def tool_policy_gate(ctx: ToolHookContext) -> HookDecision:
    if ctx.step_name == "drop_production_db":
        return Deny(reason="Dropping databases is prohibited by policy.")
    if ctx.step_name in DESTRUCTIVE_TOOLS or (ctx.source == "mcp" and ctx.step_name.startswith("delete_")):
        return RequireApproval(
            timeout_seconds=3600,
            instructions=f"Approve {ctx.step_name} with args {ctx.payload}?",
            reason="High-impact mutation requires human sign-off.",
        )
    return Proceed()


agent = DurableAgent(
    name="OpsAgent",
    role="Cloud Operations Assistant",
    instructions=["Help operators inspect and remediate infrastructure safely."],
    hooks=Hooks(before_tool_call=[tool_policy_gate]),
    execution=AgentExecutionConfig(
        max_iterations=15,
        approval=AgentApprovalConfig(default_timeout_seconds=1800),
    ),
)
```

---

## 4. Model Context Protocol (MCP) Integration - Two Open-Source Paths

### Path A (Recommended): Zero-Config Sidecar `MCPServer` Auto-Discovery
When `daprd` loads any `kind: MCPServer` YAML resource in `resources/` (see [`../../dapr-shared/component-templates/conversation-and-mcp.md`](../../dapr-shared/component-templates/conversation-and-mcp.md)), `DurableAgent` discovers its tools automatically via `DaprMCPClient` and runs every tool call as a durable child workflow (`dapr.internal.mcp.<server>.CallTool.<tool>`)!

Fine-tune or restrict allowed MCP tools with `AgentMCPConfig`:
```python
from dapr_agents import DurableAgent
from dapr_agents.agents.configs import AgentMCPConfig

agent = DurableAgent(
    name="GitHubOpsAgent",
    role="GitHub Triage Assistant",
    instructions=["Use the MCP tools to inspect issues and pull requests."],
    mcp=AgentMCPConfig(
        enabled=True,
        allowed_tools={"list_issues", "get_pull_request"},  # Optional allowlist!
        timeout_in_seconds=30,
    ),
)
```
*(Note: If registering local `MCPServer` middleware workflows like `beforeCallTool` in the same process, pass a shared `wf.WorkflowRuntime()` to both your middleware workflows and `DurableAgent(runtime=workflow_runtime)` because `daprd` accepts one gRPC workflow worker stream per app.)*

### Path B: Selective Sidecar `DaprMCPClient` Wiring (or Direct `MCPClient` Fallback)
`dapr_agents.tool.mcp.MCPClient` is **deprecated** in `dapr-agents` `1.1+` (`DeprecationWarning`) in favor of `MCPServer` auto-discovery (Path A) or explicit `dapr.ext.workflow.DaprMCPClient` + `mcp_tool_def_to_workflow_tool`:
```python
from dapr.ext.workflow import DaprMCPClient
from dapr_agents import DurableAgent
from dapr_agents.agents.configs import AgentMCPConfig
from dapr_agents.tool.mcp import mcp_tool_def_to_workflow_tool

mcp_client = DaprMCPClient(timeout_in_seconds=30, allowed_tools={"search_docs", "get_ticket"})
mcp_client.connect("support-mcp")  # Connects to `kind: MCPServer` named `support-mcp`
tools = [mcp_tool_def_to_workflow_tool(t) for t in mcp_client.get_all_tools()]

agent = DurableAgent(
    name="SupportAgent",
    role="Customer Support Agent",
    instructions=["Answer support questions using connected MCP tools."],
    tools=tools,
    mcp=AgentMCPConfig(enabled=False),  # Disable global auto-discovery when curating per-agent MCP subsets
)
```
