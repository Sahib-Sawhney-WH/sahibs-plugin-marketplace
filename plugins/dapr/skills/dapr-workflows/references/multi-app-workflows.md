# Multi-Application Polyglot Workflows (Dapr 1.16–1.19+)

Dapr Multi-Application Workflows allow a durable workflow orchestrator running in **App A** (e.g. Python `order-orchestrator`) to invoke activities in **App B** (e.g. .NET `inventory-service`) and child workflows in **App C** (e.g. Go `shipping-service`) with end-to-end mTLS, retries, trace propagation, and zero glue queues.

---

## 1. Three Mandatory Prerequisites

1. **Same Namespace**: All participating `appID`s must run in the same Kubernetes namespace (or local `dapr.yaml` topology).
2. **Shared Workflow (`actorStateStore`) Component**: Every participating `appID` MUST appear in the root `scopes:` of the **same** `actorStateStore: "true"` state store component pointing to the same backing database!
3. **String Activity / Workflow Names Across Languages**: When calling across languages, invoke the remote activity or child workflow by its **registered string name** (e.g. `"ReserveInventory"`), not a local function reference.

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: workflow-statestore
  namespace: commerce
spec:
  type: state.postgresql
  version: v2
  metadata:
    - name: connectionString
      secretKeyRef:
        name: pg-workflow
        key: uri
    - name: actorStateStore
      value: "true"
auth:
  secretStore: kubernetes
scopes:
  - order-orchestrator
  - inventory-service
  - shipping-service
```

---

## 2. Python Orchestrator Calling Remote .NET / Go Apps (`app_id=...`)

Verified against `dapr.ext.workflow` & `dapr_agents/workflow/utils/core.py`: pass `app_id="<target-app-id>"` on `ctx.call_activity` or `ctx.call_child_workflow`!

```python
from datetime import timedelta
from dapr.ext.workflow import DaprWorkflowContext, RetryPolicy, WorkflowRuntime

wfr = WorkflowRuntime()

retry = RetryPolicy(
    max_number_of_attempts=3,
    first_retry_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
)

@wfr.workflow(name="CrossAppOrderSaga")
def cross_app_order_saga(ctx: DaprWorkflowContext, order: dict):
    # 1. Invoke activity hosted in .NET `inventory-service`
    reservation = yield ctx.call_activity(
        "ReserveInventory",          # String name registered in .NET app
        input={
            "idempotencyKey": f"{ctx.instance_id}:reserve",
            "sku": order["sku"],
            "qty": order["qty"],
        },
        app_id="inventory-service",  # Cross-app target!
        retry_policy=retry,
    )

    # 2. Invoke child workflow hosted in Go `shipping-service`
    shipment = yield ctx.call_child_workflow(
        workflow="DispatchShipmentWorkflow",
        input={"orderId": order["orderId"], "reservationId": reservation["id"]},
        instance_id=f"{ctx.instance_id}:ship",
        app_id="shipping-service",   # Cross-app target!
        retry_policy=retry,
    )

    return {"status": "COMPLETED", "tracking": shipment["trackingNumber"]}
```

> **Cross-App `dapr-agents` Helper**: To invoke a remote `DurableAgent` from a Dapr Workflow, use `from dapr_agents import call_agent` -> `reply = yield call_agent(ctx, "FraudSpecialist", input={"task": "Score order"}, app_id="fraud-agent")`.

---

## 3. .NET Orchestrator Calling Remote Apps (`WorkflowTaskOptions.TargetAppId`)

Requires `Dapr.Workflow >= 1.17.0` (recommended `1.19.1+`):

```csharp
using Dapr.Workflow;

public sealed record OrderInput(string OrderId, string Sku, int Qty);
public sealed record ReservationResult(string Id, bool Reserved);

public sealed class CrossAppOrderWorkflow : Workflow<OrderInput, ReservationResult>
{
    public override async Task<ReservationResult> RunAsync(WorkflowContext context, OrderInput input)
    {
        var remoteInventory = new WorkflowTaskOptions
        {
            TargetAppId = "inventory-service",
            RetryPolicy = new WorkflowRetryPolicy(
                maxNumberOfAttempts: 3,
                firstRetryInterval: TimeSpan.FromSeconds(1))
        };

        var reservation = await context.CallActivityAsync<ReservationResult>(
            "ReserveInventory",
            input,
            remoteInventory);

        await context.CallChildWorkflowAsync<object>(
            "DispatchShipmentWorkflow",
            new { input.OrderId, ReservationId = reservation.Id },
            new ChildWorkflowTaskOptions
            {
                InstanceId = $"{context.InstanceId}:ship",
                TargetAppId = "shipping-service"
            });

        return reservation;
    }
}
```

---

## 4. Locking Down Multi-App Workflows with `WorkflowAccessPolicy` (Dapr 1.18+)

By default, any app sharing the namespace and workflow state store could attempt to schedule activities on `inventory-service`. Lock down cross-app execution with `kind: WorkflowAccessPolicy` (`dapr.io/v1alpha1` - deny-by-default once scoped to a target app):

```yaml
apiVersion: dapr.io/v1alpha1
kind: WorkflowAccessPolicy
metadata:
  name: inventory-workflow-policy
  namespace: commerce
spec:
  rules:
    - callers:
        - appID: order-orchestrator
      activities:
        - name: ReserveInventory
        - name: ReleaseInventory
scopes:
  - inventory-service
---
apiVersion: dapr.io/v1alpha1
kind: WorkflowAccessPolicy
metadata:
  name: shipping-workflow-policy
  namespace: commerce
spec:
  rules:
    - callers:
        - appID: order-orchestrator
      workflows:
        - name: DispatchShipmentWorkflow
          operations: ["schedule"]
          # Provenance gate (valid ONLY when operations == ["schedule"] and WorkflowHistorySigning is enabled in Configuration!):
          requires:
            - eventType: activity.completed
              name: ReserveInventory
              appID: inventory-service
    - callers:
        - appID: order-orchestrator
      workflows:
        - name: DispatchShipmentWorkflow
          operations: ["get", "terminate", "raise"]
scopes:
  - shipping-service
```

> **Critical Schema Rules (`DCRD-005`, `DCRD-019`)**:
> 1. `WorkflowAccessPolicy` has no `spec.defaultAction` (presence of a policy denies unlisted callers automatically), uses `callers: [{ appID: ... }]` (capital `ID`), has no `operations` on `activities[]`, and uses `"raise"` (not `"raiseEvent"`) inside `workflows[].operations`.
> 2. `requires:` (`eventType: activity.completed` | `workflow.completed`) inspects signed workflow history, which is only propagated on `schedule` AND requires `features: [{ name: WorkflowHistorySigning, enabled: true }]` in your `Configuration` CRD. Always keep `requires:` on a dedicated `operations: ["schedule"]` rule and place `get` / `terminate` / `raise` in a separate rule!
