# Workflow Patterns & Replay Determinism

## 1. How Replay Works (Why Determinism Matters)

Whenever a workflow wakes up from an activity completion, timer, external event, or process restart, Dapr **re-executes the workflow function from line 1** against its recorded history. Completed `call_activity` / `create_timer` / `wait_for_external_event` steps return their recorded results immediately without re-running. If the code emits a different command sequence than recorded in history, replay aborts with a non-determinism mismatch.

### Forbidden vs Allowed Inside Workflow Orchestrators

| Forbidden in Workflow Body | Deterministic Replacement |
| :--- | :--- |
| `datetime.now()`, `DateTime.UtcNow`, `Date.now()`, `time.Now()` | `ctx.current_utc_datetime` (Python) · `context.CurrentUtcDateTime` (.NET) · `ctx.getCurrentUtcDateTime()` (TS) · `ctx.CurrentUTCDateTime()` (Go) |
| `time.sleep()`, `Task.Delay()`, `setTimeout()` | `yield ctx.create_timer(...)` / `await context.CreateTimer(...)` |
| `uuid.uuid4()`, `Guid.NewGuid()`, `Math.random()` | `ctx.new_guid()` (Python) · `context.NewGuid()` (.NET) · or generate inside an Activity and return it |
| HTTP, DB, file I/O, `os.getenv` (if mutable across pods), `DaprClient` calls | Move into an Activity (`call_activity` / `CallActivityAsync`) |
| Logging on every replay turn | Guard with `if not ctx.is_replaying:` (Python) / `context.CreateReplaySafeLogger(...)` (.NET) |
| Unbounded `while True` loops (bloats history!) | Periodically call `ctx.continue_as_new(new_state)` / `context.ContinueAsNew(...)` |

---

## 2. Six Core Workflow Patterns

### Pattern 1: Task Chaining
Sequential steps where output of step `N` feeds step `N+1`:
```python
@wfr.workflow(name="order_pipeline")
def order_pipeline(ctx: wf.DaprWorkflowContext, order: dict):
    validated = yield ctx.call_activity(validate_order, input=order, retry_policy= DEFAULT_RETRY)
    priced = yield ctx.call_activity(calculate_price, input=validated, retry_policy=DEFAULT_RETRY)
    receipt = yield ctx.call_activity(charge_customer, input={**priced, "idempotency_key": f"{ctx.instance_id}:charge"})
    return receipt
```

### Pattern 2: Fan-Out / Fan-In (Parallel Execution)
Schedule independent tasks without `yield`/`await`, then join with `wf.when_all` / `Task.WhenAll`:
```python
@wfr.workflow(name="onboarding_workflow")
def onboarding_workflow(ctx: wf.DaprWorkflowContext, emp: dict):
    emp_id = yield ctx.call_activity(register_employee, input=emp)
    tasks = [
        ctx.call_activity(provision_email, input=emp_id),
        ctx.call_activity(enroll_benefits, input=emp_id),
        ctx.call_activity(ship_laptop, input=emp_id),
    ]
    results = yield wf.when_all(tasks)
    return {"employee_id": emp_id, "steps": results}
```

### Pattern 3: External Events + Timeout (Human-in-the-Loop Approval)
Never call `yield ctx.wait_for_external_event(...)` without a timeout or timer race (`DWF-DET-007`), or unapproved instances stay `RUNNING` forever. On Dapr `1.19+`, pass `timeout=timedelta(...)` directly (raises `TimeoutError` on expiry), or race with `wf.when_any` / `Task.WhenAny`:
```python
@wfr.workflow(name="expense_approval")
def expense_approval(ctx: wf.DaprWorkflowContext, req: dict):
    yield ctx.call_activity(notify_manager, input={"instance_id": ctx.instance_id, **req})
    try:
        # Dapr 1.19+ native timeout (for Dapr 1.15-1.18, race against ctx.create_timer(...) with wf.when_any)
        decision = yield ctx.wait_for_external_event("manager_decision", timeout=timedelta(hours=48))
    except TimeoutError:
        return {"status": "auto_rejected_timeout"}
    if decision.get("approved"):
        yield ctx.call_activity(reimburse_employee, input=req)
        return {"status": "approved"}
    return {"status": "rejected"}
```

### Pattern 4: Saga with Compensation (Distributed Rollback)
Record compensating actions as forward steps succeed, and execute them in **reverse order** on failure:
```python
@wfr.workflow(name="travel_booking_saga")
def travel_booking_saga(ctx: wf.DaprWorkflowContext, trip: dict):
    compensations: list[tuple] = []
    try:
        flight = yield ctx.call_activity(book_flight, input=trip)
        compensations.append((cancel_flight, flight["booking_id"]))

        hotel = yield ctx.call_activity(book_hotel, input=trip)
        compensations.append((cancel_hotel, hotel["booking_id"]))

        car = yield ctx.call_activity(charge_card, input=trip)
        return {"status": "confirmed", "flight": flight, "hotel": hotel, "payment": car}
    except Exception as exc:
        for comp_activity, comp_input in reversed(compensations):
            yield ctx.call_activity(comp_activity, input=comp_input, retry_policy=DEFAULT_RETRY)
        return {"status": "compensated", "error": str(exc)}
```

### Pattern 5: Child Workflows (Same-App & Cross-App in Dapr 1.18-1.19+)
Decompose large orchestrations or invoke workflows hosted on **another Dapr `app-id`**:
```python
child_result = yield ctx.call_child_workflow(
    workflow="fulfill_shipment",
    input=order,
    instance_id=f"{ctx.instance_id}:shipment",
    app_id="warehouse-service",  # Cross-app child workflow (omit for same app)
)
```

### Pattern 6: Eternal / Monitor Workflows (`continue_as_new`)
```python
@wfr.workflow(name="cluster_monitor")
def cluster_monitor(ctx: wf.DaprWorkflowContext, state: dict):
    iteration = state.get("iteration", 0)
    status = yield ctx.call_activity(poll_cluster_health, input=state["cluster_id"])
    if status == "healthy" and iteration < 1000:
        yield ctx.create_timer(ctx.current_utc_datetime + timedelta(minutes=5))
        ctx.continue_as_new({"cluster_id": state["cluster_id"], "iteration": iteration + 1})
    return {"final_status": status}
```
