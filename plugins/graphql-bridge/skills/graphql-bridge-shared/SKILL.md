---
name: graphql-bridge-shared
description: "Shared GraphQL translation topology decision matrix, canonical scalars (@oneOf, Money, UserError, Relay Node), and GQL-* validator rule catalog."
disable-model-invocation: true
user-invocable: false
---

# Shared GraphQL Bridge Reference Assets

Internal reference library for sibling `graphql-bridge` skills (`../graphql-bridge-shared/...`):

- [translation-patterns-and-rules.md](./references/translation-patterns-and-rules.md) - Topology decision matrix (Apollo Connectors `@connect`, WunderGraph Cosmo gRPC, Dapr BFF ACL, HotChocolate Fusion), canonical SDL building blocks (`Node`, `Money`, `@oneOf`, `UserError`), and `GQL-*` validator codes.
