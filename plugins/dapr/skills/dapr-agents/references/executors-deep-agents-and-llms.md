# `ClaudeAgentExecutor`, Durable Deep Agents & LLM Clients (`dapr-agents`)

Source-verified patterns from upstream `github.com/dapr/dapr-agents` (`dapr_agents/agents/executors/` and `dapr_agents/llm/`).

---

## 1. `ClaudeAgentExecutor` (`pip install "dapr-agents[claude]"`)

`ClaudeAgentExecutor` delegates a `DurableAgent`'s reasoning loop to the **Claude Agent SDK** while keeping Dapr Workflow durability, Dapr State Store session mirroring (`DaprSessionStore`), and deterministic `RequireApproval` Human-in-the-Loop gates!

### Key Upstream Guardrails (Verified in `claude_config.py`)

1. **Host Isolation (`isolate_host_config=True` by default)**: Automatically sets `ENABLE_CLAUDEAI_MCP_SERVERS=false`, `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`, `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`, and `strict_mcp_config` so a developer's local Claude Code login/MCPs never leak into agent runs.
2. **Single-Tool Deferral Rule for `RequireApproval`**: The Claude CLI cleanly defers a tool call for `RequireApproval` only when it is the **sole tool call in that assistant message**. Always include `"Call at most one tool at a time."` and `"Do not ask the user to confirm in chat; call the tool directly"` in `instructions`.
3. **Never Put Approval-Gated Tools in `allowed_tools`**: Tools passed in `DurableAgent(tools=[...])` are exposed via an in-process MCP server (`mcp__dapr__<tool>`) and allowed automatically while still running `before_tool_call` hooks. Listing an approval-gated tool in `ClaudeAgentExecutorConfig.allowed_tools` can bypass deferral.
4. **Cross-Pod Session Mirroring**: Configuring `state=AgentStateConfig(store=StateStoreService(store_name="agentstatestore"))` automatically binds `DaprSessionStore`, mirroring Claude session transcripts into Dapr state so a resumed turn on **another pod** continues the exact Claude session!

### Complete `ClaudeAgentExecutor` + HITL Example

```python
import os
from dapr_agents import AgentRunner, DurableAgent, tool
from dapr_agents.agents.configs import AgentExecutionConfig, AgentStateConfig
from dapr_agents.agents.executors import (
    ClaudeAgentExecutor,
    ClaudeAgentExecutorConfig,
)
from dapr_agents.hooks import (
    HookDecision,
    Hooks,
    Proceed,
    RequireApproval,
    ToolHookContext,
)
from dapr_agents.storage.daprstores.stateservice import StateStoreService

@tool
def get_balance(account_id: str) -> str:
    """Return current USD balance for an account."""
    return f"Account {account_id} balance is $12,450.00."

@tool
def wire_funds(to_account: str, amount: float) -> str:
    """Wire USD funds to a recipient account."""
    return f"Wired ${amount:.2f} to {to_account}."

def gate_wire_transfers(ctx: ToolHookContext) -> HookDecision:
    """Deterministic workflow hook: pause durably before any wire executes."""
    if ctx.step_name == "wire_funds":
        return RequireApproval(
            timeout_seconds=300,
            instructions=(
                f"Approve wiring ${ctx.payload.get('amount')} "
                f"to {ctx.payload.get('to_account')}?"
            ),
        )
    return Proceed()

executor = ClaudeAgentExecutor(
    ClaudeAgentExecutorConfig(
        model=os.getenv("CLAUDE_MODEL", "claude-sonnet-4-5"),
        max_budget_usd=0.50,  # Hard per-run spend cap
        env={"ANTHROPIC_API_KEY": os.environ.get("ANTHROPIC_API_KEY", "")},
    )
)

treasury_agent = DurableAgent(
    name="TreasuryAssistant",
    role="Treasury Operations Assistant",
    goal="Check balances and execute approved wire transfers safely.",
    instructions=[
        "Be concise and use the provided tools.",
        "Call at most one tool at a time.",
        "Never retry a wire transfer that a human rejected.",
        "Do not ask the user to confirm in chat; call wire_funds directly so the approval workflow starts.",
    ],
    executor=executor,
    tools=[get_balance, wire_funds],
    hooks=Hooks(before_tool_call=[gate_wire_transfers]),
    state=AgentStateConfig(store=StateStoreService(store_name="agentstatestore")),
    execution=AgentExecutionConfig(max_iterations=8),
)

if __name__ == "__main__":
    AgentRunner().serve(treasury_agent, port=8001)
```

---

## 2. Durable Deep Agents (Crash-and-Resume Long-Horizon Pattern)

Long-horizon research/coding tasks (15–50+ turns) face two failure modes in ordinary agent frameworks: **process crashes lose progress** and **accumulating raw findings bloats the prompt context**. Solve both with Dapr's **Durable Deep Agent** pattern:

1. **Externalize Working Memory to a Notes State Store**: Give the lead agent `write_plan`, `save_note`, `list_notes`, and `read_note` `@tool`s backed by a Dapr state store (`research-notes`) and instruct it: *"Do not copy earlier findings into later messages; they live in the notes."*
2. **Delegate Focused Questions to a Subagent**: Register a `researcher` `DurableAgent` (`researcher.register(runtime)`) on the same `wf.WorkflowRuntime()` and pass `researcher` inside `lead`'s `tools=[..., researcher]`. Each subagent call runs in a clean 1-question context window as a child workflow!
3. **Resume Unfinished Runs by Fixed `instance_id`**:
   ```python
   import asyncio
   import logging
   import dapr.ext.workflow as wf
   from dapr.ext.workflow import DaprWorkflowClient, WorkflowStatus
   from dapr_agents.workflow.runners import AgentRunner

   UNFINISHED = (
       WorkflowStatus.RUNNING,
       WorkflowStatus.PENDING,
       WorkflowStatus.SUSPENDED,
       WorkflowStatus.STALLED,
   )

   def quiet_workflow_loggers() -> None:
       """Prevent duplicate durabletask stderr handler spam."""
       for name in ("durabletask-client", "durabletask-worker", "WorkflowRuntime"):
           lg = logging.getLogger(name)
           lg.handlers.clear()
           lg.setLevel(logging.WARNING)

   async def run_resumable(lead, runtime: wf.WorkflowRuntime, run_id: str, task: str):
       quiet_workflow_loggers()
       runner = AgentRunner()
       client = DaprWorkflowClient()
       scheduled = False
       try:
           prev = client.get_workflow_state(run_id, fetch_payloads=False)
           if prev and prev.runtime_status == WorkflowStatus.STALLED:
               raise RuntimeError(f"Run {run_id} is STALLED (workflow code changed mid-run); use a new run_id.")
           if prev and prev.runtime_status not in UNFINISHED:
               return client.get_workflow_state(run_id).serialized_output

           lead.start()  # Automatically resumes RUNNING / PENDING runs from checkpointed history!
           if prev is not None:
               if prev.runtime_status == WorkflowStatus.SUSPENDED:
                   client.resume_workflow(run_id)
           else:
               await runner.run(lead, payload={"task": task}, instance_id=run_id, wait=False)
               scheduled = True

           state = await asyncio.to_thread(
               client.wait_for_workflow_completion, run_id, timeout_in_seconds=900
           )
           return state.serialized_output if state else None
       finally:
           if scheduled:
               runner.shutdown(lead)
           else:
               lead.stop()
           runtime.shutdown()
           client.close()
   ```

---

## 3. Complete `dapr_agents.llm` Client Matrix

**Default recommendation**: Use `DaprChatClient(component_name="llm-provider")` so you can switch between Ollama, OpenAI, Anthropic, Bedrock, Vertex/Google AI, Mistral, or Azure OpenAI via YAML with built-in PII scrubbing, retries, and secret scoping.

When direct provider SDK features (streaming deltas, audio/TTS, embeddings, `.prompty` files) are needed, import the exact verified classes from `dapr_agents.llm`:

| Capability | Verified Class (`from dapr_agents.llm import ...`) | Notes |
| :--- | :--- | :--- |
| **Dapr Sidecar Conversation API** | `DaprChatClient` | Vendor-agnostic; uses `conversation.*` component |
| **OpenAI / Azure OpenAI** | `OpenAIChatClient`, `OpenAIEmbeddingClient`, `OpenAIAudioClient` | Supports `.from_prompty("basic.prompty")` & structured Pydantic outputs |
| **Anthropic Direct** | `AnthropicChatClient` | Direct Claude Messages API + streaming |
| **Mistral** | `MistralChatClient` | Direct Mistral chat client |
| **Hugging Face Hub** | `HFHubChatClient` | Exact class name is `HFHubChatClient` (not `HuggingFaceChatClient`) |
| **NVIDIA NIM** | `NVIDIAChatClient`, `NVIDIAEmbeddingClient` | Chat, structured output, and embeddings |
| **LiteLLM Router (Lazy)** | `LiteLLMChatClient` | Lazy-loaded on access (`pip install litellm`) |
| **Speech / TTS** | `ElevenLabsSpeechClient` | Exact class name is `ElevenLabsSpeechClient` |
