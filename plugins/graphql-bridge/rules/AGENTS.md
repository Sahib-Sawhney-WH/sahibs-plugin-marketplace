# GraphQL Protocol Translation, Semantic ACL, Dapr BFF & Localization Rules

Follow these invariants whenever planning, authoring, or reviewing `.graphql` / `.gql` schemas, GraphQL BFF gateways, Federation subgraphs, Anti-Corruption Layer mappers, or `i18n` resolvers.

## 1. Anti-Corruption Layer (Semantic Translation) & Schema Hygiene (`GQL-ACL-001`, `GQL-SCHEMA-001..002`)
- **Canonical Domain Vocabulary**: Public GraphQL types and fields must reflect clean domain concepts (`Client`, `fullName`, `status: AccountStatus!`, `balance: Money!`), never raw backend columns (`cust_num`, `first_nm`, `acct_state_cd`, `bal_cents`, `statecode`). Isolate all Rename, Reshape, and Normalize logic inside pure, unit-tested ACL mapper functions.
- **Exact Money & Time Types**: Never represent currency amounts as `Float` (`GQL-SCHEMA-001`). Use a `Money` value type (`amount: Decimal!` or `amountMinor: Int!`, `currency: CurrencyCode!`) and `DateTime` (ISO-8601 UTC) scalars.
- **Bounded Connections & Typed Mutation Errors**: Expose entity collections via Relay Cursor Connections (`first: Int = 20, after: String`, max page size `<= 100`) (`GQL-SCHEMA-002`), and return typed Payload/Union errors (`UpdateClientPayload { client, errors }`) instead of raw 500 exceptions.

## 2. Protocol Translation, `DataLoader` & Dapr Integration (`GQL-NPLUS1-001`, `GQL-CACHE-001`)
- **Request-Scoped `DataLoader`s Only**: Every nested field resolver calling a downstream REST, OData, gRPC, or Dapr service MUST resolve via a `DataLoader` (`GQL-NPLUS1-001`). Create `DataLoader` instances inside per-request GraphQL context factories - **never** at module/singleton scope (`GQL-CACHE-001`), which causes cross-user authorization and cache leaks.
- **Dapr Microservice Synergy**: When translating to Dapr microservices, invoke downstream apps via Dapr Service Invocation (`/v1.0/invoke/<app-id>/method/<batch-endpoint>` or gRPC) backed by `kind: Resiliency`, external SaaS via `kind: HTTPEndpoint`, multi-system two-way mutations via **Dapr Workflows** (Saga compensation + idempotency keys), and live GraphQL Subscriptions via **Dapr Pub/Sub**.

## 3. Security, Federation v2 & `i18n` Localization (`GQL-SEC-001`, `GQL-FED-001`)
- **Gateway DoS & Field AuthZ**: Configure query depth limits (`<= 10`), query complexity/cost caps, alias/batch limits, and W3C `traceparent` propagation on every GraphQL server (`GQL-SEC-001`). Enforce authorization at the resolver/directive/policy layer (`OpenFGA`/`OPA`/Entra scopes), not solely on the outer `/graphql` route.
- **Federation v2 & Evolution**: Ensure every `@key(fields: "...")` field exists on the entity type (`GQL-FED-001`), batch `__resolveReference` via `DataLoader`, and evolve schemas non-breakingly with `@deprecated(reason: "...")` and `@override`.
- **Batched `i18n` Fallback**: Resolve localized fields (`Accept-Language` or `locale` arg) through a batched `(resource_id, locale)` `DataLoader` with deterministic BCP-47 fallback (`fr-CA -> fr -> defaultLocale`) and `sourceHash` `outdated` detection.
