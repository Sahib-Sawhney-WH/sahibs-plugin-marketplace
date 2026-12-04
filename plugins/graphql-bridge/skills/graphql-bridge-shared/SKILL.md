---
name: graphql-bridge-shared
description: "Shared GraphQL translation topology decision matrix, canonical scalars (@oneOf, Money, UserError, Relay Node), version matrix, and GQL-* validator rule catalog."
disable-model-invocation: true
user-invocable: false
---

# Shared GraphQL Bridge Reference Assets

Internal reference library for sibling `graphql-bridge` skills (`../graphql-bridge-shared/...`):

- [translation-patterns-and-rules.md](./references/translation-patterns-and-rules.md) - Topology decision matrix (Apollo Connectors `@connect`, WunderGraph Cosmo gRPC, Dapr BFF ACL, HotChocolate 16 Fusion `.far`), canonical SDL building blocks (`Node`, `Money`, `@oneOf`, `UserError`), and `GQL-*` validator codes.
- [version-matrix-and-forbidden-patterns.md](./references/version-matrix-and-forbidden-patterns.md) - Verified spec and library version floors (GraphQL Sept 2025 `@oneOf`, Federation v2.14+, Connectors v0.3 vs v0.4, HotChocolate 16 `.far` + `schema-settings.json`, Strawberry, Pothos, `gqlgen`) and forbidden anti-patterns catalog.
