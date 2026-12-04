---
description: "Plan a GraphQL Protocol Translation BFF, Semantic Anti-Corruption Layer (ACL), Federation v2 supergraph, Dapr bridge, and i18n setup via plan_graphql_translation.py"
argument-hint: "[sources-and-runtime]"
---

# `/graphql-bridge:plan` - Plan GraphQL Translation & ACL Architecture

Execute this procedural checklist to generate a complete GraphQL Protocol + Semantic ACL + Dapr + `i18n` architecture plan:

1. [ ] **Load Planner Guidance**: Read `${CLAUDE_PLUGIN_ROOT}/skills/graphql-translation-planner/SKILL.md`, `${CLAUDE_PLUGIN_ROOT}/skills/graphql-bridge-shared/references/translation-patterns-and-rules.md`, and `${CLAUDE_PLUGIN_ROOT}/skills/graphql-bridge-shared/references/version-matrix-and-forbidden-patterns.md`.
2. [ ] **Inventory Downstream Systems & Target Stack**:
   - Classify each backend (`crm:rest`, `billing:grpc`, `erp:odata`, `inventory:dapr`) and select runtime (`python-strawberry`, `dotnet-hotchocolate`, `typescript-pothos`, `apollo-connectors`, `cosmo-grpc`, or `go-gqlgen`).
3. [ ] **Run Automated Planner CLI**:
   - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-translation-planner/scripts/plan_graphql_translation.py" --sources <domain:proto,...> --runtime <stack> --dapr --i18n --emit-dir ./graphql-plan`.
4. [ ] **Review Topology, Batch Contracts & Saga Strategy**:
   - Choose Router Connectors / Cosmo gRPC for clean protocol translation, or Code-First Dapr BFF / Subgraphs for heavy Semantic ACL reshaping and compensating multi-system Saga mutations.
   - Verify every downstream service exposes a batch endpoint (`POST /v1/batch` or `?ids=...`) for request-scoped `DataLoader`s (`max_batch_size=100`).
   - Confirm Dapr `HTTPEndpoint`, `Resiliency`, and `DaprWorkflowClient` idempotency boundaries.
5. [ ] **Validate Emitted Starter Artifacts**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-review-and-validate/scripts/validate_graphql_bff.py" ./graphql-plan` to verify zero `GQL-*` findings on `schema.graphql`.
   - Present the topology recommendation and ACL mapping matrix for approval before scaffolding resolvers.
