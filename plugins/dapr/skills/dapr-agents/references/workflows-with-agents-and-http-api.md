# Durable Workflows with Agents, Complete `AgentRunner` HTTP API & Framework Checkpointers

Source-verified against upstream `dapr/dapr-agents` (`1.1.x`) and `dapr/python-sdk` (`1.19+`).

---

## 1. Complete `AgentRunner().serve(...)` HTTP & HITL Surface

When hosting a `DurableAgent` via `AgentRunner().serve(agent, port=8001)`, Dapr Agents mounts **9 endpoints**:

| Method & Path | Purpose & Payload Schema |
| :--- | :--- |
| **`POST /agent/run`** | Schedules a detached durable workflow run (`{"task": "...", "session_id": "..."}`) -> returns `{"instance_id": "<id>", "status_url": "/agent/instances/<id>"}`. |
| **`POST /agent/run/stream`** | Schedules and streams `AgentStreamChunk` frames (`Accept: text/event-stream` -> SSE; otherwise `application/x-ndjson`). Optional body keys: `"listener": {"type": "pubsub", "pubsub_name": "...", "topic": "..."}` (required if browser reload reattachment is needed) and `"include_complete_message": true`. |
| **`POST /agent/run/input`** | Answers a paused `BuiltinTool.ASK_USER` prompt: `{"request_id": "...", "target_instance_id": "...", "answer": "..."}`. |
| **`GET /agent/instances/{instance_id}`** | Returns `WorkflowState` JSON (`runtime_status`, `serialized_output`, `failure_details`) **plus** `"pending_inputs"` so reconnecting UIs can recover active `ask_user` prompts (`404` if unknown). |
| **`GET /agent/instances/{instance_id}/stream`** | Reattaches to a running `pubsub`-backed streaming session after page reload (`410 Gone` if already terminal; `409 Conflict` if `in_process` listener was used). |
| **`POST /agent/instances/{instance_id}/terminate`** | Terminates a running workflow instance. |
| **`POST /agent/instances/{instance_id}/purge`** | Purges workflow history, agent state entry, and conversation memory for `instance_id`. |
| **`GET /hitl/approvals`** | Lists all pending `RequireApproval` requests (`approval_request_id`, `instance_id`, `tool_name`, `tool_arguments`, `instructions`, `timeout_seconds`). |
| **`POST /hitl/approvals/{approval_request_id}/respond`** | Approves or rejects a paused tool call: `{"approved": true, "reason": "Verified ticket #482"}`. *(For headless `runner.workflow` / `runner.subscribe` workers without HTTP, raise the event directly on `daprd`: `POST /v1.0-beta1/workflows/dapr/{instance_id}/raiseEvent/approval_response_{approval_request_id}` with `{"approval_request_id": "<id>", "approved": true, "reason": "..."}`.)* |

> [!WARNING]
> **Critical Kubernetes `/healthz` Gotcha**: `AgentRunner().serve(agent)` does **NOT** mount a `/healthz` endpoint by default, and calling `runner.serve(agent)` inside an `async def` raises `RuntimeError`! In production Kubernetes (or when `dapr.io/enable-app-health-check: "true"`), pass your own `FastAPI` app:
> ```python
> import uvicorn
> from fastapi import FastAPI
> from dapr_agents import AgentRunner
>
> app = FastAPI()
>
> @app.get("/healthz")
> async def healthz() -> dict[str, str]:
>     return {"status": "ok"}
>
> runner = AgentRunner()
> runner.serve(agent, app=app)  # Mounts /agent/* and /hitl/* onto `app` without blocking
>
> if __name__ == "__main__":
>     uvicorn.run(app, host="0.0.0.0", port=8001)
> ```

---

## 2. Five Architectures for Combining Durable Workflows + AI Agents

Choose the right pattern for how much determinism vs LLM autonomy each step needs:

| Pattern | Control Flow Owner | Best When |
| :--- | :--- | :--- |
| **A. `@wfr.workflow` + `call_agent(ctx, ...)`** | Deterministic Workflow | Fixed multi-stage business pipeline where individual stages need multi-turn tool-using `DurableAgent` autonomy. |
| **B. `@wfr.workflow` + Typed LLM `@wfr.activity`** | Deterministic Workflow | Every step is a bounded, schema-validated Pydantic extraction/classification/drafting call (fastest, lowest token overhead). |
| **C. Agents-as-Tools (`tools=[sub]` / `agent_to_tool`)** | Lead `DurableAgent` | Lead agent decides dynamically at runtime which specialist subagents to invoke (in-process or cross-app). |
| **D. `@message_router` / `drasi_trigger`** | Pub/Sub or CDC Graph | Event-driven workflows or change-driven ambient agents triggered by broker topics or database state transitions. |
| **E. `dapr[langgraph]` / `dapr[strands]`** | Existing Agent Graph | Teams already invested in LangGraph `StateGraph` or Strands `Agent` who want plug-in Dapr State Store persistence. |

### Pattern A: Deterministic `@wfr.workflow` Orchestrating `DurableAgent` Workers (`call_agent`)

*(Note: Legacy `@task` and `@activity(agent=...)` from 0.x were removed in 1.x. Because every `DurableAgent` is a Dapr Workflow named `dapr.agents.<sanitized_name>.workflow`, parent workflows invoke agents as **child workflows** via `yield call_agent(...)`! Always pass `app_id=` unless passing `registry=`.)*

```python
# 1. Specialist Worker App (dapr run --app-id sec-reviewer ...)
import asyncio
from dapr_agents import AgentRunner, DaprChatClient, DurableAgent
from dapr_agents.workflow.utils.core import wait_for_shutdown

async def run_worker() -> None:
    reviewer = DurableAgent(
        name="SecurityReviewer",
        role="Application Security Auditor",
        instructions=["Audit diffs for auth, injection, and secret-handling flaws."],
        llm=DaprChatClient(component_name="llm-provider"),
    )
    runner = AgentRunner()
    try:
        runner.workflow(reviewer)
        await wait_for_shutdown()
    finally:
        runner.shutdown()

# 2. Deterministic Parent Workflow App (dapr run --app-id release-gate ...)
import dapr.ext.workflow as wf
from dapr_agents import call_agent, trigger_agent

wfr = wf.WorkflowRuntime()

@wfr.workflow(name="release_review_pipeline")
def release_review_pipeline(ctx: wf.DaprWorkflowContext, pr: dict) -> dict:
    # Fan-out two specialist DurableAgents in parallel as child workflows!
    sec_task = call_agent(
        ctx,
        "SecurityReviewer",
        input={"task": f"Review PR #{pr['id']}:\n{pr['diff']}"},
        app_id="sec-reviewer",
        instance_id=f"{ctx.instance_id}:sec",
    )
    perf_task = call_agent(
        ctx,
        "PerfReviewer",
        input={"task": f"Check latency regressions in PR #{pr['id']}:\n{pr['diff']}"},
        app_id="perf-reviewer",
        instance_id=f"{ctx.instance_id}:perf",
    )
    sec_msg, perf_msg = yield wf.when_all([sec_task, perf_task])
    return {
        "pr_id": pr["id"],
        "security": sec_msg.get("content", ""),
        "performance": perf_msg.get("content", ""),
    }

# From any plain script/CLI (no manual WorkflowRuntime setup required):
# raw_json = trigger_agent("SecurityReviewer", input={"task": "Check auth.py"}, app_id="sec-reviewer", timeout_in_seconds=120)
```

### Pattern B: Typed Structured LLM Calls Inside `@wfr.activity`

```python
import dapr.ext.workflow as wf
from pydantic import BaseModel
from dapr_agents import DaprChatClient

wfr = wf.WorkflowRuntime()
llm = DaprChatClient(component_name="llm-provider")

class TriageDecision(BaseModel):
    severity: str
    owner_team: str
    summary: str

@wfr.workflow(name="incident_triage_wf")
def incident_triage_wf(ctx: wf.DaprWorkflowContext, alert: dict) -> dict:
    triage = yield ctx.call_activity(classify_alert, input=alert)
    if triage["severity"] == "P1":
        yield ctx.call_activity(page_oncall, input={**triage, "idempotency_key": f"{ctx.instance_id}:page"})
    return triage

@wfr.activity(name="classify_alert")
def classify_alert(ctx: wf.WorkflowActivityContext, alert: dict) -> dict:
    resp = llm.generate(
        messages=f"Classify this production alert: {alert}",
        response_format=TriageDecision,
    )
    return TriageDecision.model_validate(resp).model_dump()
```

### Pattern C: Cross-App Agents-as-Tools (`agent_to_tool`) Without Shared Registry

In addition to single-process `tools=[subagent]` (`subagent.register(runtime)` - remember to call `runtime.shutdown()` in `finally:` because injected runtimes are not owned by `AgentRunner`!), you can expose a remote `DurableAgent` on another `app-id` as a tool with `agent_to_tool`:

```python
from dapr_agents import DurableAgent
from dapr_agents.tool.workflow.agent_tool import agent_to_tool

billing_tool = agent_to_tool(
    agent_name="BillingSpecialist",
    description="Inspect invoices, refunds, and subscription ledger entries.",
    target_app_id="billing-agent",
)

support_lead = DurableAgent(
    name="SupportLead",
    role="Customer Support Lead",
    instructions=["Delegate invoice or refund lookups to BillingSpecialist."],
    tools=[billing_tool],
)
```

### Pattern D: Pub/Sub `@message_router` Workflows & Drasi Change-Driven Agents

1. **Typed Pub/Sub -> Dapr Workflow (`@message_router`)** *(note: `payload_filter`, `model_filter`, and `mapper` must be sync `def` functions)*:
   ```python
   import dapr.ext.workflow as wf
   from dapr.clients import DaprClient
   from pydantic import BaseModel
   from dapr_agents.workflow import message_router
   from dapr_agents.workflow.utils.registration import register_message_routes
   from dapr_agents.workflow.utils.core import wait_for_shutdown

   class InvoiceSubmitted(BaseModel):
       invoice_id: str
       total_usd: float

   @message_router(pubsub="pubsub", topic="invoices", message_model=InvoiceSubmitted)
   def invoice_workflow(ctx: wf.DaprWorkflowContext, wf_input: dict) -> dict:
       return (yield ctx.call_activity("process_invoice", input=wf_input))

   async def main() -> None:
       runtime = wf.WorkflowRuntime()
       runtime.register_workflow(invoice_workflow)
       runtime.start()
       try:
           with DaprClient() as client:
               closers = register_message_routes(targets=[invoice_workflow], dapr_client=client)
               try:
                   await wait_for_shutdown()
               finally:
                   for close in closers:
                       close()
       finally:
           runtime.shutdown()
   ```

2. **Drasi Continuous Query -> `DurableAgent` (`pip install "dapr-agents[drasi]"`)**:
   Register `drasi_trigger(agent, ...)` **before** `runner.subscribe(agent)` / `serve(agent)`, and ensure the Drasi topic differs from `agent_topic`:
   ```python
   from dapr_agents import AgentRunner, DurableAgent
   from dapr_agents.agents.configs import AgentPubSubConfig
   from dapr_agents.agents.schemas import TriggerAction
   from dapr_agents.ext.drasi import DrasiOperation, drasi_trigger

   agent = DurableAgent(
       name="StockAgent",
       role="Restock Coordinator",
       pubsub=AgentPubSubConfig(pubsub_name="drasi-pubsub", agent_topic="stock-direct"),
   )
   drasi_trigger(
       agent,
       query_id="critical-low-stock",
       operations=[DrasiOperation.i, DrasiOperation.u],
       task_mapper=lambda ev, _ctx: TriggerAction(task=f"Restock SKU: {ev.payload.after.root}"),
   )
   ```

### Pattern E: LangGraph (`dapr[langgraph]`) & Strands (`dapr[strands]`) on Dapr State

```python
# 1. LangGraph Checkpointer (`uv add "dapr[langgraph]>=1.19.0"`)
from langgraph.graph import START, MessagesState, StateGraph
from dapr.ext.langgraph import DaprCheckpointer

builder = StateGraph(MessagesState)
# ... add nodes & edges ...
checkpointer = DaprCheckpointer(store_name="statestore", key_prefix="lg")
graph = builder.compile(checkpointer=checkpointer)
result = graph.invoke({"messages": [("user", "Hello")]}, {"configurable": {"thread_id": "t-1"}})

# 2. Strands Session Manager (`uv add "dapr[strands]>=1.19.0"`)
from strands import Agent
from dapr.ext.strands import DaprSessionManager

# Note: session_id must NOT contain '/' or '\' path separators!
session_mgr = DaprSessionManager.from_address(
    session_id="session-42",
    state_store_name="statestore",
    dapr_address="localhost:50001",
)
try:
    strands_agent = Agent(session_manager=session_mgr)
    reply = strands_agent("Summarize today's deployment checklist.")
finally:
    session_mgr.close()
```
