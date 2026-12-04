---
name: graphql-protocol-and-dapr-bff
description: "Implement GraphQL Protocol Translation over Dapr Service Invocation, HTTPEndpoint SaaS connectors, Resiliency policies, Dapr Durable Workflow mutations, and Dapr Pub/Sub Subscriptions."
---

# Protocol Translation & Dapr-Native GraphQL BFFs

Combine **GraphQL** (unified client contract, exact field selection, typed errors) with **CNCF Dapr** (mTLS Service Invocation, `HTTPEndpoint` external SaaS auth, `Resiliency` circuit breakers, Durable Workflows, and Pub/Sub streaming).

## Reference Blueprints
- **Python (`Strawberry` + FastAPI lifespan-shared `DaprClient` + `max_batch_size=100`) & .NET (`HotChocolate 16` + `Fusion 16` `.far` + `schema-settings.json`)**: [dapr-strawberry-and-hotchocolate.md](./references/dapr-strawberry-and-hotchocolate.md)
- **TypeScript (`Pothos` + `dataloader` + Dapr), Go (`gqlgen` + `dataloadgen` + Dapr), `graphql-transport-ws` Subscriptions, Pre-Signed Uploads & `N+1` Testing**: [pothos-gqlgen-subscriptions-and-testing.md](./references/pothos-gqlgen-subscriptions-and-testing.md)
- **Version floors & forbidden anti-patterns**: [version-matrix-and-forbidden-patterns.md](../graphql-bridge-shared/references/version-matrix-and-forbidden-patterns.md)

---

## How GraphQL Operations Map to Dapr Building Blocks

| GraphQL Operation | Dapr Building Block | Why This Pairing Shines |
| :--- | :--- | :--- |
| **Root & Batched Field `Query`** | **Service Invocation** (`invoke_method` / gRPC) + `HTTPEndpoint` | Lifespan-shared `DaprClient` + request-scoped `DataLoader` (`max_batch_size=100`) gives mTLS, retries, circuit breaking (`kind: Resiliency`), and SaaS auth isolation |
| **Single-Service `Mutation`** | **Service Invocation** (with `Idempotency-Key` header) | Direct typed command -> mapped to `UserError` payload |
| **Multi-System Two-Way `Mutation`** | **Dapr Durable Workflow** (`DaprWorkflowClient`) | Splits a canonical `updateClient` mutation across CRM + ERP + Billing with automatic retries and **Saga compensation** if step 3 fails |
| **Real-Time `Subscription`** | **Dapr Pub/Sub** (`Subscription` `v2alpha1` / streaming) | Streams workflow state transitions or domain events straight to **`graphql-transport-ws`** (`graphql-ws`) or SSE GraphQL clients (never legacy `subscriptions-transport-ws`) |
| **Binary File Uploads** | **Pre-Signed Object-Storage URL Mutation** + Dapr Workflow | Mints short-lived S3/Blob/GCS `PUT` URLs instead of deprecated `graphql-multipart-request-spec` (`Upload` scalar) |
| **`i18n` & Persisted Query Cache** | **Dapr State Store** (`state.redis` / `state.postgresql` v2) | Sub-millisecond batched `get_bulk_state` lookup for `(resource_id, locale)` translations and Trusted Documents |
| **Declarative Zero-Code Option** | **Apollo Connectors** (`@source` + `@connect`) or **Cosmo gRPC** | Point `@source(http: { baseURL: "http://localhost:3500/v1.0/invoke/orders-svc/method" })` directly at the local `daprd` sidecar! |
