# Enterprise Integrations & Reference Solution Topologies (Dapr 1.19+)

## 1. Six Battle-Tested Solution Blueprints

### Blueprint A: Event-Driven Order-to-Cash Microservices + Saga
- **Pattern**: API Gateway -> `orders-api` (`execute_state_transaction` with **Transactional Outbox** on `state.postgresql` v2) -> `pubsub` (`Subscription` v2alpha1 + DLQ + `Resiliency`) -> `fulfillment-workflow` (`DaprWorkflow` Saga with idempotency keys `f"{ctx.instance_id}:{step}"` and `is_patched` versioning).
- **Why**: Zero dual-write bugs between DB and broker, automatic retries, and deterministic compensation on payment or inventory failure.

### Blueprint B: Durable Multi-Agent Operations + MCP + Human-in-the-Loop
- **Pattern**: `coordinator` (`DurableAgent`, `OrchestrationMode.AGENT`) + domain `specialist` agents (`agent-registry` with `keyPrefix: none`, `agent-pubsub`, `agent-workflow`) + external tools via `kind: MCPServer` (with `beforeCallTool` PII-redaction workflow middleware) + deterministic `Hooks(before_tool_call=[...])` returning `RequireApproval(timeout_seconds=1800)` for mutating actions.
- **Why**: Every LLM turn, MCP tool call, and human approval gate is checkpointed in workflow history and survives pod restarts.

### Blueprint C: Large Document Ingestion, BinaryStore & Hybrid RAG Pipeline
- **Pattern**: Upload PDF/audio/image via streaming **`binarystore.*`** (`s3` / `azure.blobstorage` / `gcp.bucket`) -> start `document_ingest_workflow` passing **only the object key** -> parallel fan-out activities (`extract_text` -> `chunk_and_embed` via `conversation.*` / `dapr[rag]` -> index in **`vector.*` + `search.*`**) -> query via `DurableAgent` or `dapr[langgraph]` (`DaprCheckpointer`).
- **Why**: Keeps workflow gRPC messages under a few kilobytes while scaling CPU/LLM activities horizontally with `spec.workflow.dispatchMode: pull`.

### Blueprint D: High-Concurrency Per-Entity Digital Twin / IoT / Gaming
- **Pattern**: Streaming `pubsub.*` ingress -> **Virtual Actors** (one actor per device/session/account ID for lock-free single-threaded state + Actor Reminders; or `.NET` `Dapr.Actors.Next` state machines) + **Dapr Jobs** (`/v1.0/jobs/{name}`) for scheduled fleet rollups. Enable `global.scheduler.placement.enabled=true` on pure `1.19+` Kubernetes clusters so actor reminders route directly to the owning pod!

### Blueprint E: Multi-Cloud Portable Architecture (Write Once, Deploy to AKS / EKS / GKE)
- **Pattern**: Standardize app code on 5 logical Dapr component names (`statestore`, `pubsub`, `blobstore`, `llm-provider`, `secretstore`) + OpenTelemetry (`otel-collector:4317`).
  - **Strict Portability Option**: Managed PostgreSQL (`state.postgresql` v2) + Managed Kafka (`pubsub.kafka`) + S3-compatible object storage (`binarystore.aws.s3`) across all clouds.
  - **Cloud-Native Managed Option**: Swap only the Helm environment overlay (`values-azure.yaml` -> Cosmos/ServiceBus/Blob/KeyVault/AzureOpenAI; `values-aws.yaml` -> Aurora/SNS-SQS/S3/SecretsManager/Bedrock; `values-gcp.yaml` -> AlloyDB/PubSub/GCS/SecretManager/Gemini) with **zero code diffs**.

### Blueprint F: Legacy Strangler-Fig Modernization
- **Pattern**: Place Dapr sidecar alongside existing monolith (`dapr-migrate`), route outbound third-party REST calls through `kind: HTTPEndpoint` + `Resiliency` circuit breakers, publish CDC events into Dapr Pub/Sub, and extract one bounded workflow/microservice slice at a time behind `middleware.http.routeralias` / API Gateway.

---

## 2. Enterprise SaaS, Webhook, CDC & Gateway Integrations

### A. Outbound Third-Party SaaS APIs (`kind: HTTPEndpoint` + `Resiliency`)
Never scatter raw `httpx`/`HttpClient` retry loops and bearer secrets across services when calling Stripe, GitHub, Salesforce, ServiceNow, Slack, or Microsoft Dataverse:
1. Declare a `kind: HTTPEndpoint` (`baseUrl: https://api.stripe.com`, `headers` referencing `secretKeyRef`, or `clientTLS` mTLS) scoped via root `scopes:`.
2. Attach a `kind: Resiliency` policy (`targets.apps.<httpendpoint-name>` or outbound policy) with exponential backoff and a circuit breaker.
3. Invoke via `/v1.0/invoke/<endpoint-name>/method/<path>` - Dapr injects auth headers, W3C `traceparent` spans, Prometheus metrics, and circuit breaking automatically!

### B. Inbound SaaS Webhooks (Stripe, GitHub, Slack, Twilio, Shopify)
External webhook senders cannot speak Dapr mTLS directly. Use the **Verified Edge -> Idempotent Dapr Handoff** pattern:
1. **Edge Route**: Verify HMAC/Ed25519 signature (`Stripe-Signature`, `X-Hub-Signature-256`) against the raw request bytes in your gateway/controller within `<2s`.
2. **Idempotent Handoff**: Immediately schedule a workflow with **`instance_id=webhook_event_id`** (`AlreadyExists` in Dapr 1.19 safely deduplicates webhook retries!) OR publish to Dapr `pubsub` and return `202 Accepted`.

### C. Database Change Data Capture (CDC) -> Dapr Events & Change-Driven Agents
- **Debezium / Kafka Connect -> `pubsub.kafka`**: Stream row-level Postgres/MySQL/SQL Server/Oracle binlog changes into Kafka topics consumed by Dapr `Subscription` (`v2alpha1` CEL `routes.rules` filtering event types) with `rawPayload: "true"`. In Dapr 1.19+, `pubsub.kafka` supports opt-in **atomic consume-transform-produce transactions**!
- **CNCF Drasi -> `dapr-agents[drasi]`**: Continuously evaluate Cypher/GQL graph queries across Postgres/Cosmos/K8s sources in Kubernetes and trigger `DurableAgent` runs only when specific business state transitions occur (e.g., *"VIP order unshipped > 2 hours while stock == 0"*), eliminating polling jobs!

### D. Ingress Gateways & Service Meshes (Envoy, APIM, ALB, Istio, Linkerd)
- **North-South Ingress**: Terminate public TLS + WAF at your ingress gateway (Envoy Gateway, NGINX, Azure APIM, AWS ALB, GKE Gateway), validate end-user OIDC JWTs via Gateway or Dapr `middleware.http.bearer` + `middleware.http.ratelimit` + `middleware.http.opa`, and keep **East-West** pod-to-pod traffic on Dapr Service Invocation (`mtls.enabled: true` + `Configuration.spec.accessControl` `defaultAction: deny`).
- **Istio / Linkerd Coexistence**: In Dapr 1.19+, every `<app-id>-dapr` Kubernetes Service sets `appProtocol` automatically for mesh compatibility. Either exclude Dapr's internal mTLS port (`50002`) from double-mTLS or disable mesh sidecar injection on pure Dapr internal services.
