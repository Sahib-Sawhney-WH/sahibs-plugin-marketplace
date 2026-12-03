---
name: dapr-building-blocks
description: Scaffolds and integrates Dapr building blocks including State Management, Pub/Sub, Service Invocation, HTTPEndpoint, Jobs, Virtual Actors, Secrets, Configuration, Bindings, Locks, Crypto, and Conversation AI across Python, .NET, TypeScript, Go, and Java. Use when creating microservices or adding Dapr APIs.
---

# Dapr Building Blocks (v1.19+)

Implements production-grade Dapr microservices and building-block integrations across Python, .NET, TypeScript/Node.js, Go, and Java using 100% open-source CNCF Dapr SDKs and HTTP/gRPC APIs.

## Execution Workflow

1. **Confirm Requirements** - Identify target language/framework, deployment target (local `dapr run`, Kubernetes, Azure Container Apps, AWS, GCP), and required building blocks. If creating a Pub/Sub app and no domain event/topic is specified, ask the user for the event name, topic, fields, and subscription style (**declarative** `Subscription` v2alpha1 by default, **programmatic**, or **streaming**).
2. **Load Language & API Reference** - Read only the reference file(s) needed for the task:
   - Python (`dapr>=1.19.0`, FastAPI, async `dapr.aio.clients.DaprClient`, Jobs, Actors, SQLModel) -> [`references/python.md`](./references/python.md)
   - .NET (`Dapr.* 1.19.1+`, ASP.NET Core, `Dapr.Messaging`, `Dapr.Jobs`, `Dapr.Actors`, `Dapr.AI`) -> [`references/dotnet.md`](./references/dotnet.md)
   - TypeScript / Node.js (`@dapr/dapr 3.19.0+`, Express, Jobs, Bindings, State, Pub/Sub) -> [`references/typescript.md`](./references/typescript.md)
   - Go (`github.com/dapr/go-sdk`) & Java (`dapr-spring-bom 1.19.1+`, Spring Boot 4) -> [`references/go-and-java.md`](./references/go-and-java.md)
   - Jobs, Actors, Conversation AI, Outbox, State Query, Lock, Crypto, `HTTPEndpoint` -> [`references/advanced-apis.md`](./references/advanced-apis.md)
   - Binary Store (`binarystore.*`), Vector (`vector.*`), Search (`search.*`), Durable RAG (`dapr[rag]`), & Databricks Lakeflow (`dapr[databricks]`) -> [`references/data-rag-and-binarystore.md`](./references/data-rag-and-binarystore.md)
   - HTTP Middleware (`middleware.http.*`), Bindings (`bindings.*`), and Custom Pluggable gRPC Components -> [`references/middleware-and-pluggable.md`](./references/middleware-and-pluggable.md)
   - Unit Mocking & Ephemeral Dapr Testcontainers Integration Harnesses -> [`references/testcontainers-and-testing.md`](./references/testcontainers-and-testing.md)
   - Component YAMLs -> [`../dapr-shared/component-templates/`](../dapr-shared/component-templates/statestores.md) and [`../dapr-shared/crd-schemas.md`](../dapr-shared/crd-schemas.md)
3. **Scaffold or Edit Cleanly** - Generate runnable code, matching `resources/*.yaml` components (with root-level `scopes:` and `auth:`), and a collision-free `dapr.yaml` (see [`../dapr-cli-and-local-dev/references/multi-app-compose-and-aspire.md`](../dapr-cli-and-local-dev/references/multi-app-compose-and-aspire.md)).
4. **Verify Compilation** - Always run the language build/typecheck (`python -m compileall`, `dotnet build`, `npx tsc --noEmit`, `go build ./...`, or `mvn -q -DskipTests compile`) and fix any errors before finishing.

## Critical Building-Block Gotchas Checklist

- **Python Sync vs Async**: Never write `async with DaprClient()` using `from dapr.clients import DaprClient` (`TypeError`) or hallucinated `from dapr.clients.aio import DaprClient` (`ModuleNotFoundError`). Always use **`from dapr.aio.clients import DaprClient`** inside `async def` functions!
- **Python 1.19 Extras**: Install `"dapr[fastapi]>=1.19.0"` / `"dapr[workflow]>=1.19.0"`, never retired `dapr-ext-*` packages.
- **Pub/Sub Handler Statuses**: Unwrap CloudEvents (`event["data"]` unless `rawPayload: "true"`). Return `{"status": "SUCCESS"}` on success, `{"status": "RETRY"}` on transient errors, and `{"status": "DROP"}` on permanent poison/schema errors (routed to `deadLetterTopic`). Never return `SUCCESS` inside a catch-all `except Exception` block!
- **Pub/Sub Raw Metadata**: The metadata key is `rawPayload: "true"` (never `isRawPayload`, which `daprd` ignores).
- **Jobs Callback Path**: Dapr Scheduler (`/v1.0/jobs/{name}`) invokes `POST /job/{name}` at the **root** of your app port - never mount it under `/api/job/{name}` or `/dapr/job/{name}`.
- **Actors Endpoint**: HTTP actor method path is `/v1.0/actors/{actorType}/{actorId}/method/{methodName}` (include `/method/`), and state store must set `actorStateStore: "true"`.
- **Client Lifetime**: Reuse a singleton/DI-managed `DaprClient` where supported (.NET DI, TS `DaprClient`, Go `dapr.NewClient`, Java `DaprClient`) or `async with DaprClient()` per scope in Python `aio` - avoid leaking unclosed gRPC channels per request.
