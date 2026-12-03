# Workflow Versioning, Scaling & Production Configuration (Dapr 1.17-1.19+)

## 1. Evolving Live Workflows Without Replay Failures

| Change Type | Replay Safe Without Versioning? | Action |
| :--- | :---: | :--- |
| Editing logic *inside* an Activity body | Yes | Deploy directly |
| Changing `RetryPolicy` parameters | Yes | Deploy directly |
| Adding, removing, or reordering `call_activity`, `create_timer`, or `call_child_workflow` | **No** | Use Patching (`IsPatched`) or Named Versioning |
| Changing timer durations on in-flight runs | **No** | Guard new duration behind `IsPatched` |

### Strategy A: In-Place Patching (`is_patched` / `IsPatched`)
Supported in **Python (`dapr[workflow]>=1.19.0`), .NET (`Dapr.Workflow>=1.19.1`), Go (`go-sdk`), and TypeScript (`@dapr/dapr>=3.19.0`)**:
- Replaying pre-patch instances: `is_patched("add-fraud-check")` returns `False` -> executes old path deterministically.
- New instances (or at tip of history): `is_patched("add-fraud-check")` returns `True` -> records patch marker in history and executes new path.
- **Rules**: Use descriptive IDs (`"add-fraud-check"`), never rename/reorder active patch IDs, and remove the guard only after `dapr workflow list --app-id <app> --filter-status RUNNING` confirms zero pre-patch instances remain.

```python
@wfr.workflow(name="order_workflow")
def order_workflow(ctx: wf.DaprWorkflowContext, order: dict):
    yield ctx.call_activity(reserve_inventory, input=order)
    if ctx.is_patched("add-fraud-screen-2026-12"):
        fraud = yield ctx.call_activity(run_fraud_screen, input=order)
        if fraud["flagged"]:
            return {"status": "rejected_fraud"}
    return (yield ctx.call_activity(charge_payment, input=order))
```

### Strategy B: Named Workflow Versioning (.NET, Python, Go)
Pins running instances to the version they started on while routing new starts to `is_latest=True`:
- **Python**: `@wfr.versioned_workflow(name="order_workflow", is_latest=False)` (keep v1 registered!) and `@wfr.versioned_workflow(name="order_workflow", is_latest=True)` (v2).
- **.NET**: `using Dapr.Workflow.Versioning;` + `builder.Services.AddDaprWorkflowVersioning();`
- **Go**: `r.AddVersionedWorkflowN("OrderWorkflow", "OrderWorkflow_v1", false, OrderV1)` and `r.AddVersionedWorkflowN("OrderWorkflow", "OrderWorkflow_v2", true, OrderV2)`.
- **Java**: Uses Blue/Green drain or new workflow type name (`OrderWorkflowV2`) since Java SDK 1.19 has neither patching nor named versioning.

> [!TIP]
> **Recovering `STALLED` Instances (`VERSION_NAME_MISMATCH`)**: When a worker lacks an in-flight instance's version, Dapr puts the instance in `STALLED` rather than `FAILED`! Redeploying a worker with the missing version registered automatically heals and resumes the instance - never terminate it unless state loss is acceptable.

---

## 2. Production Concurrency, Pull Dispatch & Auto-Purge (`Configuration.spec.workflow`)

Without retention policies, completed workflow history stays in your actor state store forever! Configure `spec.workflow` in your Dapr `Configuration` CRD (verified against `dapr/pkg/apis/configuration/v1alpha1/types.go`):

```yaml
apiVersion: dapr.io/v1alpha1
kind: Configuration
metadata:
  name: workflow-prod-config
  namespace: production
spec:
  workflow:
    # Per-replica concurrency slots
    maxConcurrentWorkflowInvocations: 100
    maxConcurrentActivityInvocations: 50
    # Cluster-wide caps enforced by dapr-scheduler (Dapr 1.18+)
    globalMaxConcurrentWorkflowInvocations: 500
    globalMaxConcurrentActivityInvocations: 250
    # "pull" distributes workflow turns & activities to any replica with a free slot instead of
    # consistent-hashing ("hashed"). App-wide `dispatchMode: pull` requires BOTH
    # maxConcurrentWorkflowInvocations > 0 AND maxConcurrentActivityInvocations > 0!
    # (Or set per-activity `activityConcurrencyLimits: [{ name: HeavyAct, maxConcurrent: 10, dispatchMode: pull }]`.)
    dispatchMode: pull
    priority:
      default:
        priorityLevel: normal
        fairnessWeight: 10
    # Automatically purge terminal workflow state (Dapr 1.17+; non-retroactive, so run a one-time
    # `dapr workflow purge --all-older-than` for pre-existing historical runs!)
    stateRetentionPolicy:
      anyTerminal: 168h
      completed: 72h
      failed: 168h
      terminated: 24h
```

---

## 3. Cross-App Workflow Authorization (`WorkflowAccessPolicy`, Dapr 1.18+)

Lock down which caller `appID`s can schedule, query, raise events on, or terminate your workflows - and optionally require cryptographic propagated-history proof that a prerequisite step completed first (see [`../../dapr-shared/crd-schemas.md`](../../dapr-shared/crd-schemas.md)).
