---
description: "Eliminate N+1 downstream RPC storms with request-scoped DataLoaders across Strawberry, HotChocolate GreenDonut, TypeScript dataloader, and Go dataloadgen"
---

# `/graphql-bridge:dataloader` - Request-Scoped `DataLoader` Batching

Refactor nested GraphQL field resolvers to batch downstream REST, gRPC, OData, and Dapr calls via per-request `DataLoader`s (`skills/graphql-dataloader-and-performance/SKILL.md`), verifying zero `GQL-NPLUS1-001` or `GQL-CACHE-001` findings.
