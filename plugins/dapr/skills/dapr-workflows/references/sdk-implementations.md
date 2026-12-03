# Complete Dapr Workflow SDK Implementations (Python, .NET, TypeScript, Go, Java)

Every implementation below includes the workflow runtime, retry policy, replay-safe patterns, and the canonical HTTP management surface (`start`, `status`, `pause`, `resume`, `raise-event`, `terminate`, `purge`).

---

## 1. Python (`"dapr[workflow,fastapi]>=1.19.0"`, FastAPI)

```python
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import dapr.ext.workflow as wf
from dapr.ext.workflow.aio import DaprWorkflowClient
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# Optional: pass max_grpc_message_length=64*1024*1024 (or set DAPR_GRPC_MAX_INBOUND_MESSAGE_SIZE_BYTES) if payloads >4 MiB
wfr = wf.WorkflowRuntime()

RETRY = wf.RetryPolicy(
    max_number_of_attempts=3,
    first_retry_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    max_retry_interval=timedelta(seconds=30),
)


class OrderInput(BaseModel):
    order_id: str
    amount_cents: int


@wfr.workflow(name="order_workflow")
def order_workflow(ctx: wf.DaprWorkflowContext, data: dict[str, Any]):
    # Orchestrators MUST be synchronous `def` generators (`yield`), never `async def`!
    reserved = yield ctx.call_activity(reserve_stock, input=data, retry_policy=RETRY)
    paid = yield ctx.call_activity(
        capture_payment,
        input={**reserved, "idempotency_key": f"{ctx.instance_id}:pay"},
        retry_policy=RETRY,
    )
    return {"status": "COMPLETED", "order_id": data["order_id"], "receipt": paid}


@wfr.activity(name="reserve_stock")
async def reserve_stock(ctx: wf.WorkflowActivityContext, data: dict[str, Any]) -> dict[str, Any]:
    # Dapr 1.19+ natively supports `async def` on `@wfr.activity` (use `@functools.wraps` on any custom decorators)
    return {**data, "reserved": True}


@wfr.activity(name="capture_payment")
def capture_payment(ctx: wf.WorkflowActivityContext, data: dict[str, Any]) -> dict[str, Any]:
    return {"tx_id": f"tx-{data['order_id']}", "idempotency_key": data["idempotency_key"]}


@asynccontextmanager
async def lifespan(app: FastAPI):
    wfr.start()
    app.state.wf_client = DaprWorkflowClient()
    yield
    await app.state.wf_client.close()
    wfr.shutdown()


app = FastAPI(title="workflow-service", lifespan=lifespan)


@app.post("/workflows/start", status_code=202)
async def start_workflow(payload: OrderInput):
    client: DaprWorkflowClient = app.state.wf_client
    instance_id = await client.schedule_new_workflow(
        workflow=order_workflow,
        input=payload.model_dump(),
        instance_id=payload.order_id,
    )
    return {"instance_id": instance_id}


@app.get("/workflows/{instance_id}")
async def get_status(instance_id: str):
    client: DaprWorkflowClient = app.state.wf_client
    state = await client.get_workflow_state(instance_id, fetch_payloads=True)
    if state is None:
        raise HTTPException(status_code=404, detail="Workflow instance not found")
    return state.to_json()


@app.post("/workflows/{instance_id}/pause")
async def pause_workflow(instance_id: str):
    await app.state.wf_client.pause_workflow(instance_id)
    return {"instance_id": instance_id, "action": "paused"}


@app.post("/workflows/{instance_id}/resume")
async def resume_workflow(instance_id: str):
    await app.state.wf_client.resume_workflow(instance_id)
    return {"instance_id": instance_id, "action": "resumed"}


@app.post("/workflows/{instance_id}/events/{event_name}")
async def raise_event(instance_id: str, event_name: str, data: dict[str, Any]):
    await app.state.wf_client.raise_workflow_event(instance_id, event_name, data=data)
    return {"instance_id": instance_id, "event": event_name}


@app.post("/workflows/{instance_id}/terminate")
async def terminate_workflow(instance_id: str):
    await app.state.wf_client.terminate_workflow(instance_id)
    return {"instance_id": instance_id, "action": "terminated"}


@app.delete("/workflows/{instance_id}")
async def purge_workflow(instance_id: str):
    purged = await app.state.wf_client.purge_workflow(instance_id)
    return {"instance_id": instance_id, "purged": purged}
```
*(Note: On Dapr `1.19+`, import `from dapr.ext.workflow.aio import DaprWorkflowClient` for native `async`/`await` workflow management. On legacy Dapr `1.15-1.18`, `dapr.ext.workflow.DaprWorkflowClient` is synchronous - wrap calls in `await asyncio.to_thread(...)` so you do not block the event loop!)*

---

## 2. .NET 10 (`Dapr.Workflow 1.19.1`)

```csharp
using Dapr.Workflow;
using Dapr.Workflow.Versioning;

var builder = WebApplication.CreateBuilder(args);
builder.Services.AddDaprWorkflow(options =>
{
    options.RegisterWorkflow<OrderWorkflow>();
    options.RegisterActivity<ReserveStockActivity>();
    options.RegisterActivity<CapturePaymentActivity>();
    // For payloads >4 MiB, chain .WithGrpcMessageSizeLimits(...) or .WithBinaryStorePayloads(...)
});
builder.Services.AddDaprWorkflowVersioning();

var app = builder.Build();

app.MapPost("/workflows/start", async (OrderInput input, DaprWorkflowClient client, CancellationToken ct) =>
{
    var instanceId = await client.ScheduleNewWorkflowAsync(nameof(OrderWorkflow), input.OrderId, input);
    return Results.Accepted($"/workflows/{instanceId}", new { instanceId });
});

app.MapGet("/workflows/{instanceId}", async (string instanceId, DaprWorkflowClient client, CancellationToken ct) =>
{
    var state = await client.GetWorkflowStateAsync(instanceId, getInputsAndOutputs: true, ct);
    // IMPORTANT: GetWorkflowStateAsync returns non-null WorkflowState with Exists=false when not found!
    return !state.Exists ? Results.NotFound() : Results.Ok(state);
});

app.MapPost("/workflows/{instanceId}/pause", async (string instanceId, DaprWorkflowClient client, CancellationToken ct) =>
{
    await client.SuspendWorkflowAsync(instanceId, cancellation: ct);
    return Results.Ok(new { instanceId, action = "paused" });
});

app.MapPost("/workflows/{instanceId}/resume", async (string instanceId, DaprWorkflowClient client, CancellationToken ct) =>
{
    await client.ResumeWorkflowAsync(instanceId, cancellation: ct);
    return Results.Ok(new { instanceId, action = "resumed" });
});

app.MapPost("/workflows/{instanceId}/events/{eventName}", async (string instanceId, string eventName, object payload, DaprWorkflowClient client, CancellationToken ct) =>
{
    await client.RaiseEventAsync(instanceId, eventName, payload, ct);
    return Results.Accepted();
});

app.MapPost("/workflows/{instanceId}/terminate", async (string instanceId, DaprWorkflowClient client, CancellationToken ct) =>
{
    await client.TerminateWorkflowAsync(instanceId, cancellation: ct);
    return Results.Ok(new { instanceId, action = "terminated" });
});

app.MapDelete("/workflows/{instanceId}", async (string instanceId, DaprWorkflowClient client, CancellationToken ct) =>
{
    var purged = await client.PurgeInstanceAsync(instanceId, ct);
    return Results.Ok(new { instanceId, purged });
});

app.Run();

public sealed record OrderInput(string OrderId, int AmountCents);
public sealed record PaymentRequest(string OrderId, int AmountCents, string IdempotencyKey);

public sealed class OrderWorkflow : Workflow<OrderInput, string>
{
    private static readonly WorkflowTaskOptions DefaultRetry = new(
        new WorkflowRetryPolicy(maxNumberOfAttempts: 3, firstRetryInterval: TimeSpan.FromSeconds(1), backoffCoefficient: 2.0));

    public override async Task<string> RunAsync(WorkflowContext context, OrderInput input)
    {
        var logger = context.CreateReplaySafeLogger<OrderWorkflow>();
        logger.LogInformation("Processing order {OrderId}", input.OrderId);

        await context.CallActivityAsync<bool>(nameof(ReserveStockActivity), input, DefaultRetry);
        var txId = await context.CallActivityAsync<string>(
            nameof(CapturePaymentActivity),
            new PaymentRequest(input.OrderId, input.AmountCents, $"{context.InstanceId}:pay"),
            DefaultRetry);
        return txId;
    }
}

public sealed class ReserveStockActivity : WorkflowActivity<OrderInput, bool>
{
    public override Task<bool> RunAsync(WorkflowActivityContext context, OrderInput input) => Task.FromResult(true);
}

public sealed class CapturePaymentActivity : WorkflowActivity<PaymentRequest, string>
{
    public override Task<string> RunAsync(WorkflowActivityContext context, PaymentRequest input) =>
        Task.FromResult($"tx-{input.OrderId}");
}
```

---

## 3. TypeScript (`@dapr/dapr 3.19.0+`)

In `@dapr/dapr`, workflows are `async function*` generators yielding `ctx.callActivity(...)`:
```typescript
import { DaprWorkflowClient, WorkflowActivityContext, WorkflowContext, WorkflowRuntime } from "@dapr/dapr";

const workflowRuntime = new WorkflowRuntime();
const workflowClient = new DaprWorkflowClient();

const reserveStock = async (_ctx: WorkflowActivityContext, input: { orderId: string }) => {
  return { orderId: input.orderId, reserved: true };
};

const orderWorkflow = async function* (ctx: WorkflowContext, input: { orderId: string }): any {
  const reserved = yield ctx.callActivity(reserveStock, input);
  if (ctx.isPatched("v2-audit-log")) {
    // Replay-safe patch supported in @dapr/dapr 3.19.0+
  }
  return { status: "completed", reserved };
};

workflowRuntime.registerActivity(reserveStock);
workflowRuntime.registerWorkflow(orderWorkflow);
await workflowRuntime.start();
```

---

## 4. Go (`github.com/dapr/go-sdk/workflow`) & Java (`dapr-spring-boot-starter 1.19.1+`)

- **Go**: `w, _ := workflow.NewWorker()` -> `w.RegisterWorkflow(OrderWorkflow)` & `w.RegisterActivity(ReserveStock)` -> `w.Start()`. Inside `OrderWorkflow(ctx *workflow.WorkflowContext)`, call `ctx.CallActivity(ReserveStock, workflow.WithActivityInput(in)).Await(&out)`.
- **Java (Spring Boot 4)**: Annotate `@Component` classes implementing `io.dapr.workflows.Workflow` and `io.dapr.workflows.WorkflowActivity` (registered automatically by `dapr-spring-boot-starter`), inject `DaprWorkflowClient`, and read record outputs with `state.readOutputAs(OrderResult.class)`.
