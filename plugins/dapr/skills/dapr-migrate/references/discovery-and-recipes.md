# Migration Discovery Heuristics & Transformation Recipes

## 1. What to Migrate vs What to Leave Alone

| Existing Code Pattern | Dapr Target | Recommendation |
| :--- | :--- | :--- |
| Key-value cache/session (`redis.get`/`set`, DynamoDB `GetItem`/`PutItem`) | **State Management** (`state.*`) | **Recommended** - portable KV + ETags + encryption |
| Relational SQL joins, `GROUP BY`, `SQLModel` / `EF Core` / `JPA` queries, Redis `KEYS`/`SCAN` | Keep ORM / SQL driver (optionally add Dapr **Secrets** for DB URI + **Transactional Outbox**) | **Not Recommended** - Dapr State is KV/JSON-query, not a relational ORM replacement |
| Direct Kafka, RabbitMQ, SQS/SNS, Service Bus, GCP Pub/Sub producers & consumers | **Pub/Sub** (`pubsub.*` + `Subscription` v2alpha1) | **Recommended** - unified CloudEvents, DLQ, CEL routing & `Resiliency` |
| Outbound HTTP/gRPC to **first-party** microservices | **Service Invocation** (`/v1.0/invoke/<app-id>/method/...`) | **Recommended** (note: target service must also run with Dapr sidecar; migrate callee first or together) |
| Outbound HTTP to **third-party** APIs (Stripe, GitHub, Twilio) | **`HTTPEndpoint` CRD** + `Resiliency` | **Recommended** - offloads `secretKeyRef` auth headers, TLS, retries & circuit breakers to sidecar |
| In-process cron timers (`node-cron`, `APScheduler`, `@Scheduled`, `IHostedService` timers) | **Jobs API** (`/v1.0/jobs/{name}` -> `POST /job/{name}`) | **Recommended** - durable across restarts, no duplicate firing across `N` pod replicas! |
| Multi-step sagas, webhook wait loops, brittle retry queues | **Dapr Workflow** | **Recommended** - durable replay + Saga compensation |
| Custom Python LLM + tool retry loops (`openai`, `anthropic`, `litellm`) | **`dapr-agents` `DurableAgent`** (Python) or **`Dapr.AI` + `Dapr.Workflow`** (.NET) | **Recommended** - checkpointed turns, HITL `RequireApproval`, YAML LLM swapping |

---

## 2. Migration Assessment Report Template

Present this report and wait for confirmation before Phase 5:

```markdown
# Dapr Migration Assessment Report

Scope: `<path>` (<Language / Framework>)
Detected Backing Infrastructure: <e.g., PostgreSQL, Kafka, AWS Secrets Manager>

## Recommended Migrations
- [MIG-001] `src/payments/stripe.ts:42` - Third-party `fetch("https://api.stripe.com/...")` with env API key
  -> Target: `HTTPEndpoint` (`stripe-api`) + `Resiliency` retry/circuit-breaker + `secretKeyRef`
- [MIG-002] `src/events/producer.ts:18` - Direct `kafkajs` `producer.send({ topic: "orders" })`
  -> Target: Dapr `pubsub.kafka` pointing at existing broker (`KAFKA_BROKERS`)

## Not Recommended (Keep As-Is)
- `src/db/reporting.ts:91` - Complex multi-table SQL aggregation query (keep Prisma/SQLModel/EF Core)

## Needs Manual Review
- [MIG-003] `src/orders/pricingClient.ts:27` - Calls `pricing-service`; verify whether `pricing-service` already runs a Dapr sidecar (otherwise use `HTTPEndpoint` first, then switch to `app-id` Service Invocation).

Which items would you like to apply? (e.g., "all recommended", specific IDs like "MIG-001, MIG-002", or "none")
```

---

## 3. Infrastructure-Preserving Rule

Always map Dapr `Component` YAMLs onto the **exact broker/database the application already uses**:
- App uses `ioredis` / `redis-py` / `StackExchange.Redis` -> `state.redis` / `pubsub.redis`
- App uses `pg` / `asyncpg` / `Npgsql` -> `state.postgresql` (version `v2`)
- App uses `kafkajs` / `confluent-kafka` / `Confluent.Kafka` -> `pubsub.kafka`
- App uses `amqplib` / `pika` / `RabbitMQ.Client` -> `pubsub.rabbitmq`
- App uses `@aws-sdk/client-sqs` / `boto3` -> `pubsub.aws.snssqs` / `state.aws.dynamodb` / `secretstores.aws.secretmanager`
- App uses `@azure/service-bus` / `Azure.Messaging.ServiceBus` -> `pubsub.azure.servicebus.*` / `state.azure.cosmosdb` / `secretstores.azure.keyvault`
- App uses `@google-cloud/pubsub` -> `pubsub.gcp.pubsub` / `secretstores.gcp.secretmanager`
