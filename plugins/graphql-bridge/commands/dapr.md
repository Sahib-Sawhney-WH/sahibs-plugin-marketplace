---
description: "Wire Dapr Service Invocation, HTTPEndpoint SaaS connectors, Resiliency, Durable Workflow multi-system mutations, and Pub/Sub Subscriptions into a GraphQL BFF"
argument-hint: "[runtime-or-service-dir]"
---

# `/graphql-bridge:dapr` - Dapr-Native GraphQL BFF & Workflow Mutations

Execute this procedural checklist to integrate CNCF Dapr with your GraphQL BFF or federated subgraph:

1. [ ] **Load Dapr + GraphQL Blueprints**: Read `${CLAUDE_PLUGIN_ROOT}/skills/graphql-protocol-and-dapr-bff/SKILL.md`, `${CLAUDE_PLUGIN_ROOT}/skills/graphql-protocol-and-dapr-bff/references/dapr-strawberry-and-hotchocolate.md`, and `${CLAUDE_PLUGIN_ROOT}/skills/graphql-protocol-and-dapr-bff/references/pothos-gqlgen-subscriptions-and-testing.md`.
2. [ ] **Share `DaprClient` Across Process Lifespan**:
   - Initialize one shared `DaprClient` at startup (`app.state.dapr_client` in FastAPI `lifespan`, singleton in TS/Go/.NET) - never open a new `DaprClient` per field resolver.
3. [ ] **Batch Service Invocation Reads (`GQL-NPLUS1-001`, `GQL-CACHE-001`)**:
   - Inject request-scoped `DataLoader`s (`max_batch_size=100`) into `GraphQLContext` calling downstream batch endpoints over Dapr Service Invocation + `kind: Resiliency`.
   - Route external REST/OData SaaS calls through Dapr `kind: HTTPEndpoint` manifests so API keys stay outside application code.
4. [ ] **Orchestrate Multi-System Mutations via Dapr Workflows**:
   - Schedule deterministic Dapr Durable Workflows (`client-sync-${idempotencyKey}`) with compensating Saga rollback activities and `UserError` payloads.
5. [ ] **Configure Real-Time Subscriptions & Pre-Signed Uploads**:
   - Bridge Dapr Pub/Sub (`v2alpha1`) CloudEvents onto `graphql-transport-ws` (never `subscriptions-transport-ws`), and use pre-signed `PUT` URLs instead of `Upload` scalars.
6. [ ] **Audit Implementation**: Run `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-review-and-validate/scripts/validate_graphql_bff.py" .` and confirm zero findings.
