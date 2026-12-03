# Workflow & Pub/Sub Audit Rules (`DWF-*` & `DPS-*`)

Apply these rules statically across Python, .NET, TypeScript, Go, and Java codebases.

## 1. Workflow Determinism Rules (`DWF-DET-*`) — Scope: Workflow Orchestrator Bodies Only

| Rule ID | Severity | What to Detect in Workflow Orchestrator | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DWF-DET-001` | critical | Wall-clock calls (`datetime.now`, `time.time`, `DateTime.Now`/`UtcNow`, `Date.now`, `time.Now`, `Instant.now`) | Breaks replay when re-executed at a later timestamp | Use `ctx.current_utc_datetime` / `context.CurrentUtcDateTime` / `ctx.getCurrentUtcDateTime()` |
| `DWF-DET-002` | critical | Non-deterministic random / UUID (`random.*`, `uuid.uuid4`, `Guid.NewGuid`, `Random`, `Math.random`, `crypto.randomUUID`) | Generates different values on replay, causing history mismatch | Use `context.NewGuid()` (.NET) or generate inside an Activity |
| `DWF-DET-003` | critical | Direct I/O, HTTP, DB, filesystem, or `DaprClient` calls inside workflow body | Re-executes side effects on every replay turn and diverges on varying responses | Move into an Activity (`call_activity` / `CallActivityAsync`) |
| `DWF-DET-004` | critical | Blocking sleep or async delay (`time.sleep`, `asyncio.sleep`, `Thread.Sleep`, `Task.Delay`, `setTimeout`) | Blocks worker threads and bypasses durable timer checkpoints | Use `ctx.create_timer(...)` / `context.CreateTimer(...)` |
| `DWF-DET-005` | warning | Reading mutable globals, environment variables that differ across replicas, iterating unordered `set`s (`PYTHONHASHSEED`), or delegating via `yield from` to non-deterministic helpers | Causes subtle replay divergence across rolling upgrades or process restarts | Pass config via workflow input, keep `yield from` helpers pure, and wrap sets in `sorted(...)` before scheduling tasks |
| `DWF-DET-006` | warning | Unbounded `while True` loop without `continue_as_new` / `ContinueAsNew` | Event history grows unbounded until gRPC/state payload limits fail | Call `continue_as_new` periodically (e.g. every 100–500 iterations) |
| `DWF-DET-007` | warning | `wait_for_external_event` / `WaitForExternalEventAsync` with no timeout (`when_any` timer or `timeoutInSeconds`) | Orphaned workflow instances stay `RUNNING` forever if external caller never fires | Race against `create_timer` (or pass timeout parameter) |
| `DWF-DET-008` | info | Logging inside workflow body without `if not ctx.is_replaying:` / `CreateReplaySafeLogger` | Emits duplicate log lines on every replay turn | Guard logs with replay check |

## 2. Workflow Activity & Management Rules (`DWF-ACT-*` & `DWF-MGT-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DWF-ACT-001` | critical | Mutating external call in Activity (`POST`, payment, DB insert, `publish_event`) with no idempotency key | Activities execute **at-least-once**; retries duplicate charges/records/events | Pass deterministic key `f"{ctx.instance_id}:<step>"` from workflow |
| `DWF-ACT-002` | critical | Activity reads a secret and returns it (or workflow passes secret in activity input) | Activity inputs and outputs are persisted in plaintext in workflow state history! | Read secrets from Dapr secret store *inside* the activity that consumes them |
| `DWF-ACT-003` | warning | Swallowed exception (`except Exception: return ...`) hiding transient failures from `RetryPolicy` | Prevents Dapr Workflow from retrying transient outages | Let transient exceptions propagate; catch only permanent business errors |
| `DWF-ACT-004` | warning | Python `async def` FastAPI route calls synchronous `DaprWorkflowClient` methods directly on the event loop | Blocks uvicorn event loop under load | Wrap `DaprWorkflowClient` calls in `await asyncio.to_thread(...)` |
| `DWF-ACT-005` | warning | Heavy blocking Python activities saturating `durabletask-worker` without thread-pool headroom, OR >4 MiB activity payloads without raising gRPC channel limits | Python `durabletask-worker` shares one `ThreadPoolExecutor` across orchestrator replay turns and sync activities (starving replays!), and gRPC defaults to a 4 MiB message ceiling | Offload heavy I/O or bound concurrency so worker threads remain free for replay turns; store blobs >1 MiB in object storage (or raise `max_send_message_length` / `max_receive_message_length` + `dapr.io/max-body-size`) |
| `DWF-MGT-001` | warning | Status endpoint returns HTTP `200` when `get_workflow_state` returns `None`/`null` | Masks unknown `instance_id`s from callers | Return `404 Not Found` when state is `None` |
| `DWF-MGT-002` | info | Workflow waits on external events (`wait_for_external_event`) but app exposes no `raise-event` route (and documents no CLI trigger) | External events cannot reach the workflow over HTTP | Expose `POST /workflows/{id}/events/{eventName}` |
| `DWF-MGT-003` | warning | Completed/failed workflow instances never purged, OR custom purge sweeper omits unleased/early-exit workflow types, OR assuming `stateRetentionPolicy` purges historical runs | Actor/workflow state store grows unbounded; `Configuration.spec.workflow.stateRetentionPolicy` is **non-retroactive** (only applies to runs finishing *after* deployment) | Configure `stateRetentionPolicy` (`anyTerminal` TTL), run `dapr workflow purge --all-older-than` for pre-existing runs, and ensure custom sweepers purge **all** registered workflow types including early-exit/lease-less runs |

---

## 3. Pub/Sub Publishing, Subscription & Config Rules (`DPS-*`)

| Rule ID | Severity | What to Detect | Why It Matters | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `DPS-PUB-001` | critical | Python `async with DaprClient()` imported from synchronous `dapr.clients` instead of `dapr.clients.aio` | Crashes at runtime with `TypeError` | Import `from dapr.clients.aio import DaprClient` |
| `DPS-PUB-002` | warning | Creating a new `DaprClient` per request in .NET/Java/TS/Go without disposal/singleton DI | Exhausts gRPC channels and sockets | Inject singleton `DaprClient` via DI |
| `DPS-PUB-003` | warning | `publish_event` inside `try/except` that logs and returns HTTP `200`/`201` on failure | Caller thinks event was published while data was lost | Propagate error, retry via `Resiliency`, or use Transactional Outbox |
| `DPS-PUB-004` | warning | Bulk publish (`publish_bulk_event` / `BulkPublishEventAsync`) ignores failed entries in response | Partial batch failures are silently lost | Inspect `failedMessages` / `FailedEntries` and retry failed items |
| `DPS-SUB-001` | critical | HTTP subscriber reads payload fields directly at top level without unwrapping CloudEvent `data` (and `rawPayload` is not `"true"`) | `event.get("order_id")` evaluates to `None` in production! | Unwrap `envelope.get("data", envelope)` or bind `CloudEvent<T>` / `UseCloudEvents()` |
| `DPS-SUB-002` | critical | Subscriber catch-all `except Exception:` returns `{"status": "SUCCESS"}` (or HTTP `200` with empty body) | Transient DB/network outages ACK and permanently lose messages! | Return `{"status": "RETRY"}` for transient errors and `{"status": "DROP"}` for permanent validation errors |
| `DPS-SUB-003` | warning | Duplicate registration of the same `(pubsub, topic)` across declarative YAML AND programmatic `@dapr_app.subscribe` / `[Topic]` / `@Topic` | Ambiguous routing or duplicate delivery | Pick one subscription mechanism per topic |
| `DPS-SUB-004` | warning | Mutating subscriber handler lacks idempotency check on CloudEvent `id` or business key | Pub/Sub delivery is **at-least-once**; redeliveries re-apply mutations | Deduplicate by CloudEvent `id` or idempotent upsert |
| `DPS-CFG-003` | warning | Subscription sets `deadLetterTopic` on `pubsub` component `C`, and no `Resiliency` defines `targets.components.C.inbound.retry` | A single transient hiccup dead-letters the message immediately without retry | Add `Resiliency` inbound retry policy |
| `DPS-CFG-010` | info | `kind: Subscription` uses deprecated `apiVersion: dapr.io/v1alpha1` | Lacks `routes.rules` CEL routing and `bulkSubscribe` | Upgrade to `apiVersion: dapr.io/v2alpha1` |
| `DPS-CFG-014` | warning | Subscription metadata (YAML or `@Topic`) uses `isRawPayload` instead of `rawPayload` | `daprd` reads `rawPayload` only; `isRawPayload` is silently ignored! | Rename metadata key to `rawPayload` |
| `DPS-CFG-015` | warning | Subscription CEL `match` compares numeric JSON field without `int(...)` cast (e.g. `event.data.amount > 100`) | JSON numbers deserialize in CEL such that uncast comparisons fail or mismatch | Wrap field in `int(event.data.amount) > 100` |
| `DPS-OUTBOX-001` | critical | State store configures `outboxPublishPubsub` / `outboxPublishTopic`, while app calls `save_state` / `SaveStateAsync` instead of `execute_state_transaction` / `ExecuteStateTransactionAsync` | Dapr Transactional Outbox **only** emits pub/sub events inside a State Transaction; `save_state` writes state and silently drops the event! | Switch to `execute_state_transaction` / `POST /v1.0/state/{store}/transaction` |
