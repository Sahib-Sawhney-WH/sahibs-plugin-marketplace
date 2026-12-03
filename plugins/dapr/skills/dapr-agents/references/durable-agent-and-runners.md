# `DurableAgent` & `AgentRunner` Execution Modes (`dapr-agents` `1.x`)

## 1. `pyproject.toml` Template (Pure Open-Source)

`dapr-agents` supports Python `>=3.11,<3.15` (use `<3.14` only if adding optional `dapr-agents[vectorstore]`). It automatically pulls in `dapr[fastapi,workflow]>=1.19.0`, `fastapi`, `uvicorn`, `mcp`, and `opentelemetry-*`:

```toml
[project]
name = "weather-agent"
version = "0.1.0"
requires-python = ">=3.11,<3.15"
dependencies = [
    "dapr-agents>=1.1.0",
]
```

---

## 2. Defining a `DurableAgent`

Every LLM call and every tool call executes as a checkpointed Dapr Workflow activity. If the process or pod crashes mid-turn, restarting under `dapr run` resumes from the exact unfinished step without repeating completed LLM or tool calls.

```python
from dapr_agents import AgentRunner, DurableAgent
from dapr_agents.agents.configs import (
    AgentExecutionConfig,
    AgentMemoryConfig,
    AgentObservabilityConfig,
    AgentStateConfig,
    AgentTracingExporter,
)
from dapr_agents.llm import DaprChatClient
from dapr_agents.storage.daprstores.stateservice import StateStoreService

from tools import get_weather

agent = DurableAgent(
    name="WeatherAgent",  # Keep a constant string literal (part of workflow name!)
    role="Operations Weather Specialist",
    goal="Provide accurate weather briefings using verified tools.",
    instructions=[
        "Always call get_weather when asked about current conditions.",
        "Keep answers concise and factual.",
    ],
    tools=[get_weather],
    llm=DaprChatClient(component_name="llm-provider"),
    state=AgentStateConfig(
        store=StateStoreService(store_name="agent-workflow"),
    ),
    # Tip (dapr-agents>=1.1.0): set summarize_on_completion=False on single-turn or latency-sensitive
    # agents to skip the extra post-run LLM summarization call!
    memory=AgentMemoryConfig(summarize_on_completion=False),
    execution=AgentExecutionConfig(max_iterations=10),
    agent_observability=AgentObservabilityConfig(
        enabled=True,
        tracing_enabled=True,
        tracing_exporter=AgentTracingExporter.ZIPKIN,
        endpoint="http://localhost:9411",
        service_name="weather-agent",
    ),
)
```

> [!IMPORTANT]
> - `DurableAgent` contacts the Dapr sidecar at construction to discover metadata - always start via `dapr run -f .` or `dapr run --app-id ...`, not bare `python main.py`.
> - Never compute `name=` dynamically (e.g. `uuid4()` or timestamps): Dapr registers the workflow as `dapr.agents.<name>.workflow`, so changing `name` strands in-flight runs.

---

## 3. All Four `AgentRunner` Execution Modes

Choose the hosting mode on `AgentRunner` without changing a single line of `DurableAgent`:

### Mode A: HTTP Service (`runner.serve`) - Production REST & SSE Streaming API
Starts a FastAPI server exposing:
- `POST /agent/run` (`{"task": "..."}` -> schedules durable workflow immediately, returns `instance_id` and `status_url`)
- `POST /agent/run/stream` (`dapr-agents>=1.0.6` -> streams live SSE token/step events; also available in Python via `async for event in runner.run_stream(agent, payload={"task": "..."})`)
- `GET /agent/instances/{instance_id}` (queries workflow status & final output)

```python
runner = AgentRunner()
runner.serve(agent, port=8001)  # Must match appPort in dapr.yaml!
```

### Mode B: Headless Event-Driven Pub/Sub (`runner.subscribe`) - Ambient Background Agent
Subscribes to the agent's pub/sub topic (`AgentPubSubConfig`) and triggers an independent durable workflow run per incoming event:
```python
from dapr_agents.agents.configs import AgentPubSubConfig

# On DurableAgent:
# pubsub=AgentPubSubConfig(pubsub_name="agent-pubsub", agent_topic="weather.requests")

runner = AgentRunner()
runner.subscribe(agent)  # Blocks until SIGINT/SIGTERM, or pair with custom loop + runner.shutdown(agent)
```

### Mode C: Pure Workflow Worker (`runner.workflow`) - Invoked via `call_agent` or `trigger_agent`
Exposes no HTTP routes and no Pub/Sub subscriptions; waits for parent Dapr Workflows (`call_agent`) or scripts (`trigger_agent`):
```python
runner = AgentRunner()
runner.workflow(agent)  # Registers workflow & activities; keep process alive until shutdown
```
Triggering from outside or inside another workflow:
```python
from dapr_agents import call_agent, trigger_agent

# 1. Standalone script fire-and-wait:
result = trigger_agent("WeatherAgent", input={"task": "Weather in Tokyo?"}, app_id="weather-agent")

# 2. Inside a parent @wfr.workflow orchestrator (child workflow):
summary = yield call_agent(ctx, "WeatherAgent", input={"task": "Weather in Tokyo?"}, app_id="weather-agent")
```

### Mode D: In-Process Script / Crash-Resumable Deep Agent (`async with AgentRunner()`)
```python
import asyncio

async def main() -> None:
    async with AgentRunner() as runner:
        result = await runner.run(
            agent,
            payload={"task": "Investigate latency spike in us-east-1"},
            wait=True,
        )
        print(result)

if __name__ == "__main__":
    asyncio.run(main())
```

### Crash-and-Resume Pattern with Fixed `instance_id`
For long-running autonomous research/coding jobs that survive `Ctrl+C` or pod eviction without restarting from scratch:
1. Check `DaprWorkflowClient().get_workflow_state(RUN_ID, fetch_payloads=False)` on startup.
2. Call `agent.start()` first - if `RUN_ID` is already `RUNNING` or `PENDING`, the worker automatically resumes it from its last recorded history event without rescheduling!
3. Only call `runner.run(agent, payload={"task": ...}, instance_id=RUN_ID, wait=False)` when `previous is None`.

---

## 4. Single-Agent `dapr.yaml` & Minimal `resources/`

`dapr.yaml`:
```yaml
version: 1
common:
  resourcesPath: ./resources
  configFilePath: ./resources/tracing.yaml
  logLevel: info
apps:
  - appID: weather-agent
    appDirPath: ./weather-agent
    appPort: 8001
    daprHTTPPort: 3501
    daprGRPCPort: 50001
    metricsPort: 9091
    command: ["uv", "run", "python", "main.py"]
```
Required files in `./resources`:
- `agent-workflow.yaml` (`state.redis` / `state.postgresql` / `state.sqlite` with `actorStateStore: "true"`)
- `llm-provider.yaml` (`conversation.ollama` / `conversation.openai` / `conversation.anthropic` / etc.)
- `tracing.yaml` (`kind: Configuration` pointing at Zipkin `:9411` or OTLP `:4317`)

---

## 5. Large Payloads & gRPC Channel Tuning (`WorkflowGrpcOptions`)

By default, gRPC caps inbound and outbound workflow/activity messages at **4 MiB** (`RESOURCE_EXHAUSTED` if exceeded). While large blobs (`>1 MiB`) should ideally be stored in object storage with URIs passed through workflow state, you can tune both message limits and HTTP/2 keepalives on `DurableAgent` via `WorkflowGrpcOptions` (and pair with `dapr.io/max-body-size: "16Mi"` + `dapr.io/sidecar-memory-limit` `>= 4x` in Kubernetes):

```python
from dapr_agents.agents.configs import WorkflowGrpcOptions

grpc_opts = WorkflowGrpcOptions(
    max_send_message_length=16 * 1024 * 1024,     # 16 MiB
    max_receive_message_length=16 * 1024 * 1024,  # 16 MiB
    keepalive_time_ms=30_000,
    keepalive_timeout_ms=10_000,
)
# Pass workflow_grpc=grpc_opts on DurableAgent(...) when exchanging >4 MiB tool/LLM payloads
```
