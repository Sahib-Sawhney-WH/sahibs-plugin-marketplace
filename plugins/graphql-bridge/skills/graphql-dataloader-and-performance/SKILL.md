---
name: graphql-dataloader-and-performance
description: "Eliminate N+1 microservice fan-out storms using request-scoped DataLoaders across Strawberry, HotChocolate GreenDonut, TypeScript dataloader, and Go dataloadgen with key chunking and ordering guarantees."
---

# `DataLoader` Batching, Caching & `N+1` Prevention

Without `DataLoader`, querying 50 `Client` rows with `orders` and `balance` triggers **101 downstream RPCs**. With request-scoped `DataLoader`s, it triggers **3 RPCs** total.

## References
- **Python (`Strawberry`) & .NET (`HotChocolate 16` `GreenDonut`) DataLoader blueprints**: [dapr-strawberry-and-hotchocolate.md](../graphql-protocol-and-dapr-bff/references/dapr-strawberry-and-hotchocolate.md)
- **TypeScript (`Pothos`), Go (`gqlgen` + `dataloadgen`) & deterministic `N+1` query-count testing**: [pothos-gqlgen-subscriptions-and-testing.md](../graphql-protocol-and-dapr-bff/references/pothos-gqlgen-subscriptions-and-testing.md)
- **Version floors & forbidden anti-patterns**: [version-matrix-and-forbidden-patterns.md](../graphql-bridge-shared/references/version-matrix-and-forbidden-patterns.md)

---

## The 4 Iron Laws of `DataLoader` (`GQL-NPLUS1-001`, `GQL-CACHE-001`)

1. **Request-Scoped Lifecycle ONLY (`GQL-CACHE-001`)**:
   - Create `DataLoader` instances inside per-request `context_getter` / `context` (Python/TS), HTTP middleware (`dataloadgen` in Go), or `Scoped` DI (`GreenDonut` `[DataLoader]` in .NET).
   - **Never** assign `loader = DataLoader(...)` at module scope: User B will receive User A's cached authorized records!
   - **Lifespan-Shared Transport, Per-Request Loader**: Keep expensive gRPC/HTTP clients (`app.state.dapr_client`, `sharedDapr`) at process lifespan, and inject them into per-request `DataLoader` closures.
2. **Exact Input Key Order & Length Invariant (Python / JS `dataloader` / Go `dataloadgen`)**:
   - `load_fn(keys)` **must** return a sequence of `len(keys)` in the **exact same order** as `keys` (`return [by_id.get(k) for k in keys]`). Returning raw SQL/REST results in arbitrary order silently attaches Customer A's balance to Customer B!
   - *(Note: `.NET GreenDonut` `[DataLoader]` returns `IReadOnlyDictionary<TKey, TValue>` instead, which maps keys safely by dictionary lookup.)*
3. **Chunk Large Batches (`max_batch_size=100`)**:
   - Explicitly set `max_batch_size=100` (Python), `{ maxBatchSize: 100 }` (TS), or `dataloadgen.WithBatchCapacity(100)` (Go) so downstream REST `GET ?ids=...` never hits `HTTP 414 URI Too Long` and SQL `WHERE id IN (...)` never exceeds parameter limits.
4. **Deterministic CI `N+1` Query-Count Assertions**:
   - Wrap downstream transport spies in tests and assert that querying `25` parent nodes triggers **exact `1`** batch RPC (not `25`), preserves out-of-order key mapping, and isolates caches across requests.
