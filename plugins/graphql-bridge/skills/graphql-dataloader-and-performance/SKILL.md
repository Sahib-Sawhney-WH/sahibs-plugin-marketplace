---
name: graphql-dataloader-and-performance
description: "Eliminate N+1 microservice fan-out storms using request-scoped DataLoaders across Strawberry, HotChocolate GreenDonut, TypeScript dataloader, and Go dataloadgen with key chunking and ordering guarantees."
---

# `DataLoader` Batching, Caching & `N+1` Prevention

Without `DataLoader`, querying 50 `Client` rows with `orders` and `balance` triggers **101 downstream RPCs**. With request-scoped `DataLoader`s, it triggers **3 RPCs** total.

---

## The 4 Iron Laws of `DataLoader` (`GQL-NPLUS1-001`, `GQL-CACHE-001`)

1. **Request-Scoped Lifecycle ONLY (`GQL-CACHE-001`)**:
   - Create `DataLoader` instances inside per-request `context_getter` (Python/TS) or `Scoped` DI (`GreenDonut` `[DataLoader]` in .NET).
   - **Never** assign `loader = DataLoader(...)` at module scope: User B will receive User A's cached authorized records!
2. **Exact Input Key Order & Length Invariant (Python / JS `dataloader`)**:
   - `load_fn(keys)` **must** return a sequence of `len(keys)` in the **exact same order** as `keys` (`return [by_id.get(k) for k in keys]`). Returning raw SQL/REST results in arbitrary order silently attaches Customer A's balance to Customer B!
   - *(Note: `.NET GreenDonut` `[DataLoader]` returns `IReadOnlyDictionary<TKey, TValue>` instead, which maps keys safely by dictionary lookup.)*
3. **Chunk Large Batches (`max_batch_size=250`)**:
   - Cap `max_batch_size` (`100`-`500`) so downstream REST `GET ?ids=...` never hits `HTTP 414 URI Too Long` and SQL `WHERE id IN (...)` never exceeds parameter limits.
4. **Propagate Auth & `traceparent` Context Into `load_fn`**:
   - Pass request tenant/auth context and active OpenTelemetry span context into the request-scoped `DataLoader` closure so downstream batch calls carry the caller's W3C trace and tenant scope.
