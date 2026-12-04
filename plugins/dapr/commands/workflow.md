---
description: "Design, scaffold, version, or convert diagrams into deterministic Dapr 1.19+ durable workflows across Python, .NET, TypeScript, Go, and Java"
---

# `/dapr:workflow` - Durable Dapr Workflows

Create or evolve deterministic Dapr Workflows using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-workflows/SKILL.md`.

## Supported Patterns & Capabilities

- **Patterns**: Task chaining, fan-out/fan-in (`when_all` / `Task.WhenAll`), Saga with reverse compensation, Monitor (`continue_as_new`), Human-in-the-Loop (`wait_for_external_event` + durable timer race `when_any`), and Child Workflows (`call_child_workflow` with deterministic `instance_id`).
- **Diagram-to-Workflow**: Pass an image, Mermaid flowchart, or BPMN 2.0 XML file to convert directly into runnable workflow + activity code (`${CLAUDE_PLUGIN_ROOT}/skills/dapr-workflows/references/from-diagram.md`).
- **Safe Zero-Downtime Versioning (Dapr 1.19+)**: `ctx.is_patched("v2")` / `context.IsPatched("v2")` and side-by-side named workflow versions.
- **Scale & Security**: Per-activity `activityConcurrencyLimits[].dispatchMode: pull` (with `maxConcurrentActivityInvocations > 0`) or app-wide `dispatchMode: pull` (with both `maxConcurrentWorkflowInvocations > 0` and `maxConcurrentActivityInvocations > 0`), `stateRetentionPolicy` (`1.17+`), and `kind: WorkflowAccessPolicy` (`dapr.io/v1alpha1`, with `WorkflowHistorySigning` enabled when using `requires:`).

## Non-Negotiable Determinism Rules

1. **Zero I/O, `datetime.now()`, `uuid4()`, `random`, or `sleep` inside the orchestrator** - use `ctx.current_utc_datetime`, `ctx.new_guid()`, `ctx.create_timer(...)`, and move all I/O/LLM calls into Activities.
2. **Serializable small payloads**: Pass single JSON-serializable dicts/records/DTOs; store blobs >64 KB in a state/object store and pass keys (or configure SDK gRPC message limits alongside `dapr.io/max-body-size` if exceeding 4 MiB).
3. **Python SDK**: Install `"dapr[workflow]>=1.19.0"` (never retired `dapr-ext-workflow` on `1.19+`). Note that `dapr.ext.workflow.DaprWorkflowClient` is synchronous (`with DaprWorkflowClient() as client:`); in `async def` handlers, use **`from dapr.ext.workflow.aio import DaprWorkflowClient`** (`1.19+`) or `asyncio.to_thread(...)` (`1.15-1.18`).

## Examples

```text
/dapr:workflow order-fulfillment --pattern saga --lang python
/dapr:workflow invoice-approval --pattern approval --lang dotnet
/dapr:workflow ./docs/checkout-flow.mmd --lang typescript
```
