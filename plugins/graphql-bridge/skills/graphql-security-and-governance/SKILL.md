---
name: graphql-security-and-governance
description: "Harden GraphQL gateways and BFFs with query depth, complexity/cost, alias, and batch limits, Trusted Documents / persisted queries, production introspection lock, and field-level AuthZ."
---

# GraphQL Gateway Security, DoS Prevention & Field-Level AuthZ

A GraphQL translation layer amplifies small client queries into expensive multi-service backend calls. Harden every GraphQL endpoint before production exposure.

## References
- **Version floors & forbidden security anti-patterns**: [version-matrix-and-forbidden-patterns.md](../graphql-bridge-shared/references/version-matrix-and-forbidden-patterns.md)
- **`graphql-transport-ws` `onConnect` auth & pre-signed object-storage uploads**: [pothos-gqlgen-subscriptions-and-testing.md](../graphql-protocol-and-dapr-bff/references/pothos-gqlgen-subscriptions-and-testing.md)

---

## Mandatory 7-Layer Defense (`GQL-SEC-001`)

1. **Query Depth Limit (`max_depth <= 8-10`)**: Blocks cyclic queries (`client { orders { client { orders { ... } } } }`) via `QueryDepthLimiter(8)` (Strawberry), `depthLimit(8)` / `useDepthLimit({ maxDepth: 8 })` (Apollo/Yoga), or `.AddMaxExecutionDepthRule(8)` (HotChocolate 16).
2. **Alias & Batch Amplification Caps (`max_aliases <= 15`)**: Blocks `{ a1: client(id:"1"){balance} a2: client(id:"2"){balance} ... a500: ... }` rate-limit bypass and brute-force attacks.
3. **Lexical Token & Cost Complexity Limits (`max_tokens <= 1000`, cost budget)**: Rejects megabyte query strings and deep fan-out via `MaxTokensLimiter(1000)`, `.ModifyCostOptions(...)`, or `extension.FixedComplexityLimit(1000)` (`gqlgen`).
4. **Guard Introspection in Production (`GQL-SEC-001`)**: Never hardcode `introspection: true` on production `ApolloServer` or `createYoga` gateways; gate via `process.env.NODE_ENV !== "production"` and publish SDL to your schema registry in CI.
5. **Trusted Documents / Persisted Operations (First-Party Apps)**: Allowlist build-time SHA-256 query hashes from web/mobile apps so arbitrary ad-hoc GraphQL queries cannot execute in production.
6. **Field-Level Authorization & Subscription `onConnect` Verification (`@authenticated`, `@requiresScopes`, OpenFGA/OPA)**:
   - Route-level auth on `POST /graphql` is **never** enough because a single query can traverse public `Product.title` AND sensitive `Client.taxId`. Enforce scope/policy checks directly on sensitive types/fields, and verify Bearer JWTs + expiry inside `graphql-transport-ws` `onConnect`.
7. **Pre-Signed Object-Storage Uploads (Ban Multipart `Upload`)**: Never accept binary `multipart/form-data` (`scalar Upload`) on `/graphql`; issue short-lived, size-bounded pre-signed `PUT` URLs instead.
