---
name: graphql-security-and-governance
description: "Harden GraphQL gateways and BFFs with query depth, complexity/cost, alias, and batch limits, Trusted Documents / persisted queries, production introspection lock, and field-level AuthZ."
---

# GraphQL Gateway Security, DoS Prevention & Field-Level AuthZ

A GraphQL translation layer amplifies small client queries into expensive multi-service backend calls. Harden every GraphQL endpoint before production exposure.

---

## Mandatory 6-Layer Defense (`GQL-SEC-001`)

1. **Query Depth Limit (`max_depth <= 8-10`)**: Blocks cyclic queries (`client { orders { client { orders { ... } } } }`).
2. **Alias & Batch Amplification Caps (`max_aliases <= 15`)**: Blocks `{ a1: client(id:"1"){balance} a2: client(id:"2"){balance} ... a500: ... }` rate-limit bypass and brute-force attacks.
3. **Lexical Token & Cost Complexity Limits (`max_tokens <= 1000`, cost budget)**: Rejects megabyte query strings before AST execution.
4. **Disable Unauthenticated Introspection in Production**: Disable `__schema` / `__type` for anonymous callers in production; publish schemas to your registry/portal in CI instead.
5. **Trusted Documents / Persisted Operations (First-Party Apps)**: Allowlist build-time SHA-256 query hashes from web/mobile apps so arbitrary ad-hoc GraphQL queries cannot execute in production.
6. **Field-Level Authorization (`@authenticated`, `@requiresScopes`, OpenFGA/OPA)**:
   - Route-level auth on `POST /graphql` is **never** enough because a single query can traverse public `Product.title` AND sensitive `Client.taxId` or `Client.balance`. Enforce scope/policy checks directly on sensitive types and fields!
