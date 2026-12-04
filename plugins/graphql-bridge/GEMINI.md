# GEMINI.md - GraphQL Bridge Extension

You have access to **GraphQL Bridge** (`graphql-bridge` `v1.1.0`) for planning and building **GraphQL Protocol Translation BFFs**, **Semantic Anti-Corruption Layers (ACL)**, **Federation v2 / HotChocolate 16 Fusion (`.far`) subgraphs**, **Dapr-backed resolvers/workflows**, and **GraphQL `i18n` Localization**.

## Core Guardrails
1. **Batch Downstream Calls (`GQL-NPLUS1-001`, `GQL-CACHE-001`)**: Route nested field lookups through request-scoped `DataLoader`s (`load` / `load_many`) - never make per-item HTTP/gRPC/Dapr calls in field resolvers, and never share a global `DataLoader` across requests.
2. **Clean Canonical Contracts (`GQL-ACL-001`, `GQL-SCHEMA-001`, `GQL-SCHEMA-002`)**: Translate legacy fields (`cust_num`, `acct_state_cd`) inside ACL mappers, never use `Float` for money, and paginate collection fields (`first`/`after` Relay connections).
3. **Gateway Hardening & Dapr Synergy (`GQL-SEC-001`, `GQL-FED-001`)**: Enforce query depth/complexity/alias limits, validate Federation v2 `@key` entities, and use Dapr Service Invocation + `Resiliency` (reads) and Dapr Workflows (multi-service mutations) when running on Dapr.
