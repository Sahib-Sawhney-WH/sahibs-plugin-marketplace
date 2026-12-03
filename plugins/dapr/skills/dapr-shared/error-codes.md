# Dapr Runtime Error Codes Reference (v1.19+)

Lookup table of official `daprd` error codes returned across HTTP/gRPC responses and sidecar logs, with root causes and open-source CNCF Dapr fixes.

---

## Workflows API Errors

| Error Code | Cause | Resolution |
| :--- | :--- | :--- |
| `ERR_START_WORKFLOW` | Workflow not registered or Scheduler/Placement unreachable | Confirm workflow runtime is started (`wf_runtime.start()`), `dapr_scheduler` & `dapr_placement` are healthy, and `actorStateStore: "true"` is configured. |
| `ERR_GET_WORKFLOW` | Workflow instance missing or purged | Check instance ID or `stateRetentionPolicy` auto-purge settings in `Configuration`. |
| `ERR_TERMINATE_WORKFLOW` | Instance already completed/terminated | Query `dapr workflow history --instance-id <id> --app-id <app>` before terminating. |
| `ERR_PAUSE_WORKFLOW` / `ERR_RESUME_WORKFLOW` | Invalid state transition | Only `RUNNING` workflows can be paused and `SUSPENDED` workflows resumed. |
| `ERR_RAISE_EVENT_WORKFLOW` | Event raised to non-existent or completed workflow | Verify instance ID and matching `wait_for_external_event("<name>")`. |
| `ERR_PURGE_WORKFLOW` | Attempted to purge an active workflow | Terminate or wait for terminal state (`COMPLETED`, `FAILED`, `TERMINATED`) first. |
| `ERR_INSTANCE_ID_TOO_LONG` / `ERR_INSTANCE_ID_INVALID` | Invalid instance ID format | Keep instance IDs `<= 64` chars using alphanumeric characters and hyphens. |
| `ERR_INSTANCE_DUPLICATE_ID` | Workflow with identical `instance_id` is already active | Use unique deterministic keys (e.g., `order-{order_id}`) or purge terminal instances. |
| `ERR_WORKFLOW_COMPONENT_NOT_FOUND` | Actor/workflow state store not loaded | Ensure exactly one state store component sets `actorStateStore: "true"` and is in `scopes`. |

---

## Virtual Actors Errors

| Error Code | Cause | Resolution |
| :--- | :--- | :--- |
| `ERR_ACTOR_RUNTIME_NOT_FOUND` | Actor runtime not initialized or no `actorStateStore` | Set `actorStateStore: "true"` on one state store and verify `dapr-placement` is running. |
| `ERR_ACTOR_INSTANCE_MISSING` | Actor ID missing or deactivated | Verify actor URL `/v1.0/actors/{actorType}/{actorId}/method/{methodName}`. |
| `ERR_ACTOR_INVOKE_METHOD` | Target actor method failed or wrong signature | Inspect target app logs and registered actor type/method names. |
| `ERR_ACTOR_STATE_GET` / `ERR_ACTOR_STATE_TRANSACT_SAVE` | State store error or ETag conflict | Verify state store supports transactional operations (`state.postgresql`, `state.redis`, `state.azure.cosmosdb`). |
| `ERR_ACTOR_REMINDER_CREATE` / `GET` / `DELETE` | Scheduler or actor state store failure | In Dapr 1.15+, actor reminders use the **Scheduler** control-plane service - verify `dapr-scheduler` pods/container. |
| `ERR_ACTOR_DRAIN_ONGOING` / `ERR_ACTOR_PLACED_ELSEWHERE` | Placement table rebalancing during rollout | Transient during pod scale/rollout; configure `kind: Resiliency` actor retries. |
| `ERR_ACTOR_NO_HOST` | No healthy pod registered for actor type | Verify app exposes `GET /dapr/config` (or SDK actor registration) on `dapr.io/app-port`. |

---

## State Management Errors

| Error Code | Cause | Resolution |
| :--- | :--- | :--- |
| `ERR_STATE_STORE_NOT_FOUND` | Component name mismatch or excluded by `scopes` | Check `curl http://localhost:3500/v1.0/metadata` for loaded components and verify root-level `scopes:`. |
| `ERR_STATE_STORE_NOT_CONFIGURED` | Component `Init()` failed (bad credentials/host) | Inspect `daprd` startup logs (`component loaded` vs `process component ... error`). |
| `ERR_STATE_SAVE` / `ERR_STATE_GET` / `ERR_STATE_DELETE` | Backend error or ETag mismatch | Check network/IAM permissions and `concurrency: first-write` ETag handling. |
| `ERR_STATE_TRANSACTION` | Store does not implement transactional API | Switch to a transactional store (`state.postgresql` v2, `state.redis`, `state.mongodb`, `state.azure.cosmosdb`). |
| `ERR_STATE_QUERY` / `ERR_STATE_QUERY_NOT_SUPPORTED` | Invalid query JSON or unsupported backend | Verify JSON query syntax (`filter`, `sort`, `page`) and query-capable state store. |

---

## Pub/Sub Errors

| Error Code | Cause | Resolution |
| :--- | :--- | :--- |
| `ERR_PUBSUB_NOT_FOUND` / `ERR_PUBSUB_NOT_CONFIGURED` | Pub/Sub component missing, out of scope, or failed init | Verify `metadata.name` matches `pubsubname` and check root `scopes:`. |
| `ERR_PUBSUB_EMPTY_TOPIC` / `ERR_TOPIC_NAME_EMPTY` | Empty topic parameter | Pass a non-empty topic string. |
| `ERR_PUBSUB_FORBIDDEN` | Blocked by `publishingScopes` or `subscriptionScopes` | Update topic namespace/scope allowlists on the `pubsub.*` component metadata. |
| `ERR_PUBSUB_PUBLISH_MESSAGE` | Broker rejected publish | Check broker connectivity, ACLs/IAM, and message size limits. |
| `ERR_PUBSUB_CLOUD_EVENTS_SER` / `ERR_PUBSUB_EVENTS_SER` | Malformed CloudEvent or JSON payload | Pass `data_content_type="application/json"` or set `rawPayload: "true"` (never `isRawPayload`). |
| `ERR_PUBSUB_GET_SUBSCRIPTIONS` | App failed to respond on `/dapr/subscribe` | Prefer declarative `Subscription` (`dapr.io/v2alpha1`), or ensure `dapr.io/app-port` matches the listening app port. |
| `ERR_PUBSUB_OUTBOX` | Transactional Outbox misconfigured | Ensure the state store component has `outboxPublishPubsub` and `outboxPublishTopic` metadata and transactional support. |

---

## Scheduler / Jobs API Errors

| Error Code | Cause | Resolution |
| :--- | :--- | :--- |
| `DAPR_SCHEDULER_NOT_CONNECTED` / `NOT_ENABLED` | Sidecar not connected to `dapr_scheduler` | Run `dapr init` locally or ensure `dapr-scheduler` StatefulSet (3 replicas in HA) is running in Kubernetes. |
| `DAPR_SCHEDULER_CREATE_ERROR` | Invalid `schedule` / `dueTime` or payload | Use valid `@every 5m`, 6-field cron, or ISO-8601 `dueTime`, and expose `POST /job/{name}` at the root of `app-port`. |
| `DAPR_SCHEDULER_ALREADY_EXISTS` | Duplicate job name without `overwrite: true` | Pass `overwrite: true` (Dapr 1.16+) when rescheduling deterministic job names, or delete first. |
| `DAPR_SCHEDULER_NOT_FOUND` | Job expired or never scheduled | Handle 404 gracefully when polling/deleting one-shot jobs. |

---

## Secrets, Configuration, Lock, Crypto & Bindings Errors

| Error Code | Cause | Resolution |
| :--- | :--- | :--- |
| `ERR_SECRET_STORE_NOT_FOUND` / `NOT_CONFIGURED` | Secret store missing or auth failed | Verify `secretstores.*` component and Workload Identity / `auth.secretStore`. |
| `ERR_SECRET_GET` / `ERR_SECRET_PERMISSION_DENIED` | Key missing or denied by `Configuration.secrets.scopes` | Check secret key name and Dapr secret scoping policy. |
| `ERR_CONFIGURATION_STORE_NOT_FOUND` / `GET` / `SUBSCRIBE` | Config store missing or key error | Verify `configuration.*` component (`configuration.redis`, `configuration.postgres`, `configuration.azure.appconfig`). |
| `ERR_LOCK_STORE_NOT_FOUND` / `ERR_TRY_LOCK` / `ERR_UNLOCK` | Lock contention or expired lease | Check `lock.*` component and retry backoff when `try_lock` returns `success=False`. |
| `ERR_CRYPTO_PROVIDER_NOT_FOUND` / `ERR_CRYPTO_ENCRYPT` / `DECRYPT` | Crypto component or key wrap error | Verify `crypto.*` component and key permissions (e.g., Key Vault / KMS wrap/unwrap). |
| `ERR_INVOKE_OUTPUT_BINDING` | Output binding target failed or invalid `operation` | Check `operation` (`create`, `get`, `post`, `delete`) against the specific `bindings.*` spec. |

---

## Direct Service Invocation, MCP & Sidecar Health Errors

| Error Code | Cause | Resolution |
| :--- | :--- | :--- |
| `ERR_DIRECT_INVOKE` | Target `app-id` not found, port mismatch, or ACL deny | Check `dapr.io/app-id`, `dapr.io/app-port`, `HTTPEndpoint` `baseUrl`, and `Configuration.accessControl`. |
| `ERR_HEALTH_NOT_READY` / `OUTBOUND_NOT_READY` / `APPHEALTH_NOT_READY` | Sidecar waiting on components or app health probe | Probe `/v1.0/healthz/outbound` before startup Dapr calls; check app `/healthz` if `dapr.io/enable-app-health-check: "true"`. |
| `ERR_API_UNIMPLEMENTED` | API blocked by `APIAccessRule` or older runtime | Upgrade `daprd` to `v1.19+` and inspect `Configuration.api.allowed` / `denied`. |
| `ERR_MALFORMED_REQUEST` / `ERR_BAD_REQUEST` | Invalid JSON payload or HTTP verb | Validate request body and content-type headers. |

---

## Fast Diagnostic Sequence

```bash
# 1. Inspect loaded components, subscriptions, HTTPEndpoints, and MCPServers on a running sidecar
curl -s http://localhost:3500/v1.0/metadata | python -m json.tool

# 2. Check outbound sidecar readiness
curl -i http://localhost:3500/v1.0/healthz/outbound

# 3. Inspect Kubernetes control plane & sidecar logs
dapr status -k
kubectl logs deploy/<app> -c daprd --tail=100
```
