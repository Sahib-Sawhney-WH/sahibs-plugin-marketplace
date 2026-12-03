# GitHub Copilot Instructions - GraphQL Bridge

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md) when designing or reviewing `.graphql` schemas, BFF resolvers, Federation subgraphs, or Anti-Corruption Layer mappers:
- Batch downstream REST/gRPC/OData/Dapr calls via request-scoped `DataLoader`s, isolate legacy naming inside bidirectional ACL mappers, avoid `Float` for currency, paginate lists with Relay connections, enforce query depth/complexity limits, and use Dapr Workflows for multi-backend mutations.
