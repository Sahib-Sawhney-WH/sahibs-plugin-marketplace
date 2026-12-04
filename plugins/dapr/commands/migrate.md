---
description: "Assess and incrementally migrate existing microservices, message consumers, cron jobs, or AI agents to open-source Dapr 1.19+"
---

# `/dapr:migrate` - Incremental Dapr Migration

Perform a read-only codebase discovery, present a **Migration Assessment Report** for approval, and migrate integration sites incrementally to Dapr 1.19+ using `${CLAUDE_PLUGIN_ROOT}/skills/dapr-migrate/SKILL.md`.

## Phased Workflow

1. **Phase 1: Read-Only Discovery** (never edit code yet):
   - Scan dependencies and call sites for direct Redis/Postgres KV caches, Kafka/RabbitMQ/ServiceBus/SQS SDKs, hardcoded HTTP `fetch`/`httpx`/`HttpClient` service URLs, cron libraries (`APScheduler`, `node-cron`, `@Scheduled`), custom Saga/Temporal/Celery state machines, and LangGraph/CrewAI/OpenAI agent loops.
2. **Phase 2: Migration Assessment Report (Approval Gate)**:
   - Present a prioritized table mapping each integration site -> target Dapr building block (`state.*`, `pubsub.*` + `Subscription` v2alpha1, Service Invocation / `HTTPEndpoint`, Jobs API `/v1.0/jobs`, Dapr Workflow, or `dapr-agents` `DurableAgent`), effort, risk, and rollback plan.
   - **Wait for user confirmation** on which slice(s) to migrate first.
3. **Phase 3: Incremental Per-Site Migration & Verification**:
   - Migrate one integration boundary at a time, generate matching `./resources/` and `dapr.yaml`, validate with `validate_dapr.py`, and run build + unit tests after each step.

## Examples

```text
/dapr:migrate
/dapr:migrate ./services/billing-service --focus pubsub
```
