# AGENTS.md - GraphQL Bridge (Protocol Translation, Semantic ACL, Dapr BFF & i18n)

This plugin equips AI coding agents to plan, architect, implement, and guardrail **GraphQL Translation Microservices, BFFs, and Federated Subgraphs** across **Python (`Strawberry`), .NET (`HotChocolate 16` + `Fusion 16` `.far` + `GreenDonut`), TypeScript (`Apollo Server` / `GraphQL Yoga` / `Apollo Router` / `WunderGraph Cosmo` / `Pothos`), and Go (`gqlgen` + `dataloadgen`)**, with first-class integration for **CNCF Dapr**, **Dataverse/OData**, **REST/OpenAPI**, and **gRPC**.

Covers all three architectural dimensions of GraphQL translation:
1. **Protocol Translation**: Translating a single client GraphQL query/mutation/subscription into downstream Dapr Service Invocation, REST/OData, gRPC, Pub/Sub, or Durable Workflow calls.
2. **Semantic / Schema Translation (Anti-Corruption Layer - ACL)**: Shielding consumers from legacy/third-party naming (`cust_num`, `acct_state_cd`, `bal_cents`) via canonical domain schemas, bidirectional rename/reshape/normalize mappers, and two-way mutation splitting.
3. **Language Localization (`i18n`)**: Serving localized content with BCP-47 fallback chains (`fr-CA -> fr -> en-US`), `outdated` hash tracking, and batched `DataLoader` resolution.

## Skill Routing Table

| Skill | When to Activate |
| :--- | :--- |
| [`skills/graphql-translation-planner`](./skills/graphql-translation-planner/SKILL.md) | Planning a GraphQL BFF, Gateway, or Translation microservice across REST, gRPC, OData/Dataverse, Legacy ERP/SaaS, Dapr, and i18n sources (`scripts/plan_graphql_translation.py`). |
| [`skills/graphql-protocol-and-dapr-bff`](./skills/graphql-protocol-and-dapr-bff/SKILL.md) | Implementing Protocol Translation over Dapr Service Invocation (`invoke_method` / gRPC), `HTTPEndpoint` SaaS calls, `Resiliency`, Dapr Workflow async mutations, and Dapr Pub/Sub GraphQL Subscriptions. |
| [`skills/graphql-semantic-acl-and-mutations`](./skills/graphql-semantic-acl-and-mutations/SKILL.md) | Designing canonical GraphQL domain schemas and Anti-Corruption Layer mappers (Rename, Reshape, Normalize `Money`/enums/ISO-8601/opaque IDs, and Two-Way Mutation Splitting + Saga compensation). |
| [`skills/graphql-dataloader-and-performance`](./skills/graphql-dataloader-and-performance/SKILL.md) | Eliminating `N+1` downstream RPC storms with request-scoped `DataLoader` (`Strawberry`, `GreenDonut`, JS `dataloader`, `dataloadgen`) without cross-request cache leaks. |
| [`skills/graphql-federation-and-evolution`](./skills/graphql-federation-and-evolution/SKILL.md) | Designing Apollo Federation v2 / Cosmo subgraphs (`@key`, `@shareable`, `@external`, `@override` strangler migrations), Relay Cursor Connections, and non-breaking `@deprecated` evolution. |
| [`skills/graphql-i18n-localization`](./skills/graphql-i18n-localization/SKILL.md) | Building centralized GraphQL Localization (`i18n`) microservices or field resolvers with BCP-47 locale fallback, `sourceHash` staleness detection, Dapr state caching, and `DataLoader` batching. |
| [`skills/graphql-security-and-governance`](./skills/graphql-security-and-governance/SKILL.md) | Hardening GraphQL endpoints with query depth limits, cost/complexity budgets, alias-amplification caps, persisted queries, production introspection control, and field-level AuthZ (`OpenFGA`/`OPA`/Entra). |
| [`skills/graphql-review-and-validate`](./skills/graphql-review-and-validate/SKILL.md) | Auditing `.graphql`/`.gql` SDL schemas and Python/TS/C#/Go resolver code via `scripts/validate_graphql_bff.py`. |
| [`skills/graphql-bridge-shared`](./skills/graphql-bridge-shared/SKILL.md) | Shared canonical scalar/error-union conventions, protocol-mapping patterns, and `GQL-*` validator rule catalog (`../graphql-bridge-shared/...`). Not directly user-invocable. |

## Non-Negotiable GraphQL Translation Invariants

1. **Zero `N+1` RPC Storms & Request-Scoped `DataLoader`s (`GQL-NPLUS1-001`, `GQL-CACHE-001`)**: Never perform per-row HTTP/gRPC/Dapr Service Invocation inside nested entity field resolvers; always batch via `DataLoader`, and instantiate `DataLoader` **per HTTP request** inside `context_getter` / DI scope (never as a global singleton, which leaks data across users/tenants!).
2. **Strict Anti-Corruption Boundary (`GQL-ACL-001`, `GQL-SCHEMA-001`)**: Never leak raw downstream column names (`cust_num`, `acct_state_cd`, `first_nm`, `bal_cents`, `statecode`) into public `.graphql` SDL, and never use IEEE-754 `Float` for monetary fields (use `Money { amount: Decimal!, currency: CurrencyCode! }` or integer minor units).
3. **Bounded Pagination & DoS Limits (`GQL-SCHEMA-002`, `GQL-SEC-001`)**: Paginate collection relationships (`first: Int! = 20, after: String` returning `*Connection`), enforce max query depth (`<= 10`) + complexity/alias limits, and disable unauthenticated introspection in production.
4. **Two-Way Mutation Atomicity**: When a single GraphQL mutation splits writes across multiple downstream systems (e.g., CRM + Billing), require an idempotency key and orchestrate multi-step writes via a **Dapr Workflow** (or Saga compensation) rather than fire-and-forget partial updates.
