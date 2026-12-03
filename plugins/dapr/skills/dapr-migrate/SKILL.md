---
name: dapr-migrate
description: Incrementally migrates existing Python, .NET, TypeScript/Node.js, Go, or Java applications to open-source Dapr building blocks, workflows, and agents with an upfront Migration Assessment Report and per-step build/test verification. Use when adding Dapr to an existing codebase.
---

# Incremental Migration to Dapr

Safely migrates an **existing** application (Python, .NET, TypeScript/Node.js, Go, or Java) onto open-source Dapr building blocks, Workflows, or Dapr Agents - one approved integration point at a time, never rewriting whole files blindly.

## Strict Safety & Execution Phases

1. **Resolve Scope & Existing Adoption** - Detect language, web framework, existing build/typecheck/test commands, and any partial Dapr setup (`dapr.yaml`, `components/`/`resources/`, Dapr SDK dependencies).
2. **Git Safety Gate** - Run `git status`. If dirty, ask the user to commit or stash before starting. Offer to work on a dedicated branch (e.g., `feat/dapr-migration`) and leave changes uncommitted by default (never `git push` unless explicitly requested).
3. **Read-Only Discovery** - Scan the codebase using the heuristics in [`references/discovery-and-recipes.md`](./references/discovery-and-recipes.md) across all 8 candidate categories:
   - Secrets (`os.getenv` / Vault / AWS Secrets Manager / Key Vault SDK calls)
   - Key-Value State (Redis `GET`/`SET`, DynamoDB KV, Cosmos point-reads - *do not migrate complex relational SQL joins/ORM queries!*)
   - Pub/Sub (`kafkajs`, `confluent-kafka`, `pika`, `amqplib`, `@azure/service-bus`, `boto3` SNS/SQS, `@google-cloud/pubsub`, `MassTransit` / `MediatR`)
   - Input/Output Bindings (webhooks, S3/Blob uploads, SMTP, queues)
   - Service Invocation & `HTTPEndpoint` (first-party service HTTP/gRPC calls vs external third-party REST APIs)
   - Scheduled Jobs (`node-cron`, `APScheduler`, `Celery beat`, `Hangfire`, `Quartz`, `@Scheduled`)
   - Durable Workflows (hand-rolled state machines, multi-step sagas, queue-chained compensation pipelines)
   - AI / LLM Calls & Agent Loops (direct OpenAI/Anthropic/Bedrock SDK loops -> Dapr Conversation API or `dapr-agents` `DurableAgent`)
4. **Present Migration Assessment Report & Wait for Approval** - Emit the structured Assessment Report (Recommended vs Not Recommended vs Manual Review, pointing components at the backing infra the app *already uses* - never swap Postgres/Kafka for a fresh Redis unless asked!). **Stop and get explicit user approval before modifying any file.**
5. **Scaffold Dapr Foundation** - Add only the Dapr SDK packages and `resources/*.yaml` components needed for the approved items, plus `dapr.yaml` (or Kubernetes / ACA manifests).
6. **Apply Approved Edits One Call-Site at a Time** - Process in safe order (**Secrets -> State -> Pub/Sub -> Bindings -> Service Invocation / `HTTPEndpoint` -> Jobs -> Workflows / Agents**). After **every single item**, run the project's build/typecheck and test suite; fix or revert immediately if anything fails.
7. **Write `DAPR_MIGRATION.md`** - Document migrated `file:line` sites, deferred candidates, component mappings, and local/cloud run instructions without clobbering the project's existing `README.md`.
