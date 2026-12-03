# Advanced Dapr Building Blocks & Canonical HTTP Endpoints

Exact HTTP endpoints and architectural patterns for Dapr 1.19+ building blocks.

## 1. Complete Sidecar HTTP Endpoint Quick Reference (`localhost:3500`)

| Building Block | Method & Path | Critical Notes |
| :--- | :--- | :--- |
| **Healthz (Sidecar)** | `GET /v1.0/healthz` & `GET /v1.0/healthz/outbound` | Use `/v1.0/healthz/outbound` in startup gates when your app makes Dapr calls during startup! (Never `/v1.0/virtual-actors/runtime/healthz` - that does not exist.) |
| **Metadata** | `GET /v1.0/metadata` | Lists loaded components, subscriptions, actor types, workflows, and `MCPServer` resources. |
| **Service Invocation** | `ANY /v1.0/invoke/{appIdOrHttpEndpoint}/method/{methodPath}` | Works for both Dapr `app-id`s and named `kind: HTTPEndpoint` resources! |
| **State Management** | `POST /v1.0/state/{store}` · `GET /v1.0/state/{store}/{key}` · `DELETE /v1.0/state/{store}/{key}` · `POST /v1.0/state/{store}/bulk` · `POST /v1.0/state/{store}/transaction` | Transactions require transactional stores (Redis, Postgres, Cosmos DB, MongoDB, SQLite). |
| **State Query** | `POST /v1.0-alpha1/state/{store}/query` | JSON filter/sort/page queries on supported stores (Postgres v2, MongoDB, Cosmos DB, Redis RediSearch). |
| **Pub/Sub Publish** | `POST /v1.0/publish/{pubsub}/{topic}` · `POST /v1.0/publish/bulk/{pubsub}/{topic}` | Add `?metadata.rawPayload=true` when publishing raw non-CloudEvent payloads. |
| **Jobs (Stable 1.18+)** | `POST /v1.0/jobs/{name}` · `GET /v1.0/jobs/{name}` · `DELETE /v1.0/jobs/{name}` | Callback hits **`POST /job/{name}`** on your app root! (`v1.0-alpha1/jobs/{name}` still aliases for older SDKs.) |
| **Workflows** | `POST /v1.0-beta1/workflows/dapr/{workflowName}/start?instanceID={id}` | Prefer language `DaprWorkflowClient` SDKs over raw HTTP for workflows. |
| **Virtual Actors** | `POST /v1.0/actors/{actorType}/{actorId}/method/{methodName}` | Note `/method/` segment is mandatory! State tx: `POST /v1.0/actors/{type}/{id}/state`. List/get timers & reminders (1.19+): `GET /v1.0/actors/{type}/{id}/timers[/{name}]`, `GET /v1.0/actors/{type}/{id}/reminders`. |
| **Binary Store (1.19+)** | `PUT` · `POST` · `GET` · `DELETE` `/v1.0-alpha1/binarystore/{store}/{fileName}` | Streaming chunked upload/download across S3, Azure Blob/ADLS, GCS, OCI, and in-memory (`data-rag-and-binarystore.md`). |
| **Vector & Search (1.19+)** | `/v1.0-alpha1/vector/{store}/...` · `/v1.0-alpha1/search/{store}/...` | Dense vector similarity search & full-text document indexing (`vector.meilisearch`, `search.meilisearch`). |
| **Secrets** | `GET /v1.0/secrets/{store}/{key}` · `GET /v1.0/secrets/{store}/bulk` | Restrict via `Configuration.spec.secrets.scopes`. |
| **Configuration** | `GET /v1.0/configuration/{store}?key=k1&key=k2` | Subscribe via gRPC or HTTP `/v1.0/configuration/{store}/subscribe`. |
| **Bindings** | `POST /v1.0/bindings/{bindingName}` (`{"operation": "create", "data": ..., "metadata": ...}`) | Input bindings `POST /{bindingName}` (or configured `route`) on your app port. |
| **Distributed Lock** | `POST /v1.0-alpha1/lock/{store}` · `POST /v1.0-alpha1/unlock/{store}` | Body: `{"resourceId": "...", "lockOwner": "...", "expiryInSeconds": 60}`. Always check response `status` (`0` = UNLOCK_SUCCESS). |
| **Cryptography** | `PUT /v1.0-alpha1/crypto/{component}/encrypt` · `PUT /v1.0-alpha1/crypto/{component}/decrypt` | Streams raw bytes using `dapr-key-name` and `dapr-key-wrap-algorithm` headers - raw keys never enter app memory! |
| **Conversation AI** | `POST /v1.0-alpha2/conversation/{llmComponent}/converse` | Supports `inputs`, `contextId`, `temperature`, `scrubPII`, `tools` (OpenAI function-calling schema), and `toolChoice`. |

---

## 2. Transactional Outbox Pattern (Zero Dual-Write Bugs)

Instead of saving state AND calling `publish_event` separately (which can diverge on crash), enable Outbox on your transactional state store (`state.postgresql`, `state.redis`, `state.cosmosdb`, etc.):

```yaml
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: statestore
spec:
  type: state.postgresql
  version: v2
  metadata:
    - name: connectionString
      secretKeyRef:
        name: postgres-credentials
        key: connection-string
    - name: outboxPublishPubsub
      value: "pubsub"
    - name: outboxPublishTopic
      value: "orders"
```

When you execute a state transaction (`POST /v1.0/state/statestore/transaction` or `client.execute_state_transaction` / `ExecuteStateTransactionAsync`), Dapr atomically commits the state change AND publishes the event!

> [!WARNING]
> **Critical Outbox Trap (`DPS-OUTBOX-001`)**: Dapr Transactional Outbox **ONLY** publishes events when you call the **State Transaction API** (`execute_state_transaction` / `ExecuteStateTransactionAsync` / `POST /v1.0/state/{store}/transaction`). Calling ordinary `save_state` / `SaveStateAsync` (`POST /v1.0/state/{store}`) writes the key to the database and **silently emits zero pub/sub events**!

---

## 3. Conversation API (`/v1.0-alpha2/conversation/{name}/converse`)

When calling an LLM from Go, Java, TypeScript, Rust, or curl without `dapr-agents`:

```json
POST http://localhost:3500/v1.0-alpha2/conversation/llm-provider/converse
Content-Type: application/json

{
  "inputs": [
    {
      "messages": [
        { "ofUser": { "content": [{ "text": "Summarize order #4821 status." }] } }
      ],
      "scrubPII": true
    }
  ],
  "temperature": 0.2,
  "tools": [
    {
      "function": {
        "name": "lookup_order",
        "description": "Fetch order details by ID",
        "parameters": {
          "type": "object",
          "properties": { "order_id": { "type": "string" } },
          "required": ["order_id"]
        }
      }
    }
  ],
  "toolChoice": "auto"
}
```
Benefits provided transparently by the Dapr sidecar: provider credential isolation, prompt caching (`cacheTTL`), bidirectional PII scrubbing (`scrubPII: true`), `Resiliency` retries/circuit-breakers, and Prometheus metrics (`dapr_component_conversation_*`).
