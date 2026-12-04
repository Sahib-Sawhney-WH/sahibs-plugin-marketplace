---
description: "Migrate fields incrementally from a legacy REST/ERP monolith into modern domain microservices behind a GraphQL Anti-Corruption Layer using @override"
argument-hint: "[legacy-field-or-subgraph]"
---

# `/graphql-bridge:strangler` - Strangler-Fig Microservice Migration

Execute this procedural checklist to migrate fields off a legacy monolith onto modern microservices with zero client query changes:

1. [ ] **Load Strangler & ACL Guidance**: Read `${CLAUDE_PLUGIN_ROOT}/skills/graphql-federation-and-evolution/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/graphql-semantic-acl-and-mutations/SKILL.md`.
2. [ ] **Freeze Canonical Public Contract (`GQL-ACL-001`)**:
   - Expose normalized domain types (`Client`, `Money`, `AccountStatus`) in the legacy ACL subgraph (`legacy-erp-subgraph`) so mobile/web consumers never bind to raw ERP schemas.
3. [ ] **Stand Up Target Domain Subgraph**:
   - Implement the matching `@key(fields: "id")` entity (`GQL-FED-001`) in the new microservice subgraph (`modern-billing-subgraph`) with request-scoped `DataLoader` batching (`max_batch_size=100`).
4. [ ] **Canary Traffic Shift via `@override`**:
   - Annotate migrated fields with `@override(from: "legacy-erp-subgraph", label: "percent(10)")` (Federation `v2.7+`), compare parity metrics and error rates, and ramp `10% -> 50% -> 100%`.
   - For Hot Chocolate 16 gateways, update `schema-settings.json`, compose `./gateway.far`, and roll out cleanly.
5. [ ] **Retire Legacy Resolver Non-Breakingly**:
   - Once `@override` is 100% live, delete the dead legacy resolver path; use `@deprecated(reason: "...")` until telemetry shows `0` callers before removing any legacy fields.
6. [ ] **Audit Subgraphs**: Run `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-review-and-validate/scripts/validate_graphql_bff.py" ${ARGUMENTS:-.}` and verify zero findings.
