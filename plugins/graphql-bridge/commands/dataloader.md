---
description: "Eliminate N+1 downstream RPC storms with request-scoped DataLoaders across Strawberry, HotChocolate GreenDonut, TypeScript dataloader, and Go dataloadgen"
argument-hint: "[resolver-dir-or-file]"
---

# `/graphql-bridge:dataloader` - Request-Scoped `DataLoader` Batching

Execute this procedural checklist to eliminate `N+1` downstream fan-out storms without introducing cross-tenant cache leaks:

1. [ ] **Load Batching Rules**: Read `${CLAUDE_PLUGIN_ROOT}/skills/graphql-dataloader-and-performance/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/graphql-protocol-and-dapr-bff/references/pothos-gqlgen-subscriptions-and-testing.md`.
2. [ ] **Scan for Existing `N+1` & Singleton Bugs**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-review-and-validate/scripts/validate_graphql_bff.py" ${ARGUMENTS:-.}` to locate `GQL-NPLUS1-001` and `GQL-CACHE-001` violations.
3. [ ] **Enforce Per-Request `DataLoader` Instantiation**:
   - Create fresh `DataLoader` instances inside per-request `GraphQLContext` (Python/TS), HTTP middleware (Go `dataloadgen`), or `Scoped` DI (.NET 8/9/10 GreenDonut `[DataLoader]`).
4. [ ] **Bound Batch Sizes & Preserve Exact Key Order**:
   - Configure `max_batch_size=100` (Python), `{ maxBatchSize: 100 }` (TS), or `dataloadgen.WithBatchCapacity(100)` (Go).
   - Index batch responses into a lookup map and return `[by_id.get(k) for k in keys]` so unordered SQL/REST responses never swap records between users.
5. [ ] **Add Deterministic Query-Count Tests**:
   - Wrap a transport spy in unit tests asserting that resolving `25` parent entities executes **exact `1`** batch RPC, preserves reversed-key accuracy, and isolates caches across requests.
6. [ ] **Re-Validate**: Re-run `validate_graphql_bff.py` to confirm zero `GQL-NPLUS1-001` and `GQL-CACHE-001` findings.
