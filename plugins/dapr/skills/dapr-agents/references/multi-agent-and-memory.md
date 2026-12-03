# Multi-Agent Orchestration, Memory, Hot-Reload & Extensions (`dapr-agents`)

## 1. Multi-Agent Coordinator + Specialists (`OrchestrationMode`)

In a distributed multi-agent deployment, each agent runs as its own Dapr app (`appID` in `dapr.yaml` or Kubernetes `Deployment`) sharing:
1. **`agent-registry`** state store (**MUST set `keyPrefix: none`** so every app reads/writes the same team registry keys!).
2. **`agent-pubsub`** pub/sub broker (each agent listens on `<lowercased-name>.topic`, NEVER equal to `broadcast_topic="agents.broadcast"`, preventing self-trigger loops!).
3. **`agent-workflow`** state store (`actorStateStore: "true"`).

At runtime, the Coordinator reads `agent-registry`, plans with its LLM (`OrchestrationMode.AGENT`, or `RANDOM` / `ROUNDROBIN`), and **dispatches subtasks as durable cross-app child workflows** (`ctx.call_child_workflow`) to each specialist's `appID`!

### `coordinator/main.py`
```python
from dapr_agents import AgentRunner, DurableAgent
from dapr_agents.agents.configs import (
    AgentExecutionConfig,
    AgentPubSubConfig,
    AgentRegistryConfig,
    AgentStateConfig,
    OrchestrationMode,
)
from dapr_agents.llm import DaprChatClient
from dapr_agents.storage.daprstores.stateservice import StateStoreService

coordinator = DurableAgent(
    name="Coordinator",
    role="Incident Response Coordinator",
    instructions=[
        "Coordinate specialist agents to diagnose and remediate incidents.",
        "Delegate metrics analysis to MetricsSpecialist and log analysis to LogsSpecialist.",
    ],
    llm=DaprChatClient(component_name="llm-provider"),
    state=AgentStateConfig(store=StateStoreService(store_name="agent-workflow")),
    registry=AgentRegistryConfig(store=StateStoreService(store_name="agent-registry")),
    pubsub=AgentPubSubConfig(
        pubsub_name="agent-pubsub",
        agent_topic="coordinator.topic",
        broadcast_topic="agents.broadcast",
    ),
    execution=AgentExecutionConfig(
        orchestration_mode=OrchestrationMode.AGENT,
        max_iterations=20,
    ),
)

AgentRunner().serve(coordinator, port=8000)
```

### `metrics-specialist/main.py`
```python
from dapr_agents import AgentRunner, DurableAgent
from dapr_agents.agents.configs import (
    AgentExecutionConfig,
    AgentPubSubConfig,
    AgentRegistryConfig,
    AgentStateConfig,
)
from dapr_agents.llm import DaprChatClient
from dapr_agents.storage.daprstores.stateservice import StateStoreService
from tools import query_prometheus

specialist = DurableAgent(
    name="MetricsSpecialist",
    role="Prometheus Metrics Analyst",
    goal="Inspect latency, error rate, and saturation metrics for services.",
    instructions=["Use query_prometheus to inspect golden signals."],
    tools=[query_prometheus],
    llm=DaprChatClient(component_name="llm-provider"),
    state=AgentStateConfig(store=StateStoreService(store_name="agent-workflow")),
    registry=AgentRegistryConfig(store=StateStoreService(store_name="agent-registry")),
    pubsub=AgentPubSubConfig(
        pubsub_name="agent-pubsub",
        agent_topic="metricsspecialist.topic",
        broadcast_topic="agents.broadcast",
    ),
    execution=AgentExecutionConfig(max_iterations=10),
)

AgentRunner().serve(specialist, port=8001)
```

---

## 2. Deterministic Workflow Agent Patterns (`call_agent`)

When step order is known upfront, prefer a deterministic `@wfr.workflow` orchestrating `DurableAgent` workers (`runner.workflow(agent)`) via `call_agent(ctx, ...)`:
- **Prompt Chaining**: `draft = yield call_agent(ctx, "DraftAgent", ...)` -> `final = yield call_agent(ctx, "EditorAgent", input={"task": draft}, ...)`
- **Routing**: Classify intent first, then `if route == "billing": yield call_agent(ctx, "BillingAgent", ...)`
- **Parallelization**: `results = yield wf.when_all([call_agent(ctx, "SecAudit", ...), call_agent(ctx, "PerfAudit", ...)])`
- **Evaluator-Optimizer**: Loop bounded by `for attempt in range(3):` calling Generator then Critic until `score >= threshold`.

---

## 3. Memory Architecture (Per-Run vs Cross-Session)

- **Built-in Per-Run Memory**: Whenever `state=` (or `agent-workflow`) is configured on `DurableAgent`, `ConversationDaprStateMemory` stores conversation turns in that store under `{agent}:_memory_{workflow_instance_id}`. Each new `POST /agent/run` creates a new `workflow_instance_id` with fresh history. Never use `ConversationListMemory` without `state=` in production (loses history on crash).
- **Cross-Session / Long-Context Memory**: Store user profiles, session transcripts, or research notes in a dedicated Dapr state store (e.g. `notes-store`) keyed by `user_id` or `session_id` via `@tool` functions or `DaprSessionStore` (`DaprSessionStoreConfig`).

---

## 4. Live Persona & Model Hot-Reload (`RuntimeSubscriptionConfig`)

Update an agent's `role`, `goal`, `instructions`, or LLM config live without restarting pods by subscribing to a Dapr Configuration store (`configuration.redis`, `configuration.postgres`, `configuration.azure.appconfig`):

```python
from dapr_agents.agents.configs import RuntimeConfigKey, RuntimeSubscriptionConfig

hot_reload = RuntimeSubscriptionConfig(
    store_name="runtime-config",
    keys=[
        RuntimeConfigKey.AGENT_ROLE,
        RuntimeConfigKey.AGENT_GOAL,
        RuntimeConfigKey.AGENT_INSTRUCTIONS,
    ],
)
agent = DurableAgent(name="AdaptiveAgent", role="Initial Role", configuration=hot_reload, ...)
```

---

## 5. Official Open-Source Extensions (`dapr-agents[...]`)

- **Change-Driven Agents (`dapr-agents[drasi]`)**: React continuously to graph/database state transitions emitted by CNCF Drasi on Kubernetes.
- **Claude Agent Executor (`dapr-agents[claude]`)**: `ClaudeAgentExecutor` + `ClaudeAgentExecutorConfig` + `DaprSessionStore` for durable coding/file sessions.
- **Sandboxed Code Execution**: `DockerCodeExecutor` (container-isolated) and `LocalCodeExecutor` from `dapr_agents`.
