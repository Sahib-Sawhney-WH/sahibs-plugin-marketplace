# GraphQL Translation Topologies, Canonical SDL Primitives & `GQL-*` Rules

## 1. Choosing the Right GraphQL Translation Topology

| Topology | Best When | How Protocol + Semantic Translation Runs |
| :--- | :--- | :--- |
| **1. Dapr-Backed Code-First BFF / ACL** (`Strawberry` Python, `HotChocolate 16` .NET, `Pothos` TS, `gqlgen` Go) | Heavy **Semantic ACL** reshaping across legacy ERP/CRM/OData + multi-service **Two-Way Mutations** | Request-scoped `DataLoader` (`max_batch_size=100`) -> lifespan-shared Dapr Service Invocation / `HTTPEndpoint` (reads) + Dapr Durable Workflows (multi-system Saga mutations) + Dapr Pub/Sub (`graphql-transport-ws` Subscriptions) |
| **2. Declarative Router REST Connectors** (`Apollo Router v2.15.0+` + `@source`/`@connect`) | Clean REST/OData APIs needing zero-server GraphQL Federation composition | Schema directives (`connect/v0.4` + `federation/v2.14`, `federation_version >= 2.14.1`) map HTTP routes and JSON `selection` templates in the Router (use `$."@odata.nextLink"` for `@`-prefixed OData keys) |
| **3. Edge-GraphQL to gRPC Mesh** (`WunderGraph Cosmo Router` + `wgc` `.proto` subgraphs) | High-throughput polyglot microservices wanting strict `.proto` contracts without subgraph GraphQL overhead | Router translates GraphQL queries into batched gRPC calls directly against generated Protobuf services |
| **4. Federated Domain Subgraphs** (`Apollo Federation v2` / `HotChocolate 16 Fusion .far`) | Multiple autonomous domain teams owning slices of a shared supergraph (`Client`, `Order`, `Product`) | Subgraphs expose `@key` entities (`schema-settings.json` + `.far` in Fusion 16); `@override(from: "legacy-acl")` migrates fields off legacy monoliths incrementally with zero client breakage |

---

## 2. Canonical SDL Building Blocks (Never Leak Backend Quirks)

```graphql
scalar DateTime
scalar Decimal
scalar CurrencyCode

"""Global Relay identity hiding heterogeneous CRM/ERP/Billing primary keys (e.g. 'cli_8492')."""
interface Node {
  id: ID!
}

"""Exact monetary value (never use IEEE-754 Float for money!)."""
type Money {
  amount: Decimal!
  amountMinor: Int!
  currency: CurrencyCode!
}

"""Spec-standard @oneOf polymorphic lookup input."""
input ClientLookupInput @oneOf {
  id: ID
  email: String
  externalAccountRef: String
}

type UserError {
  code: String!
  field: [String!]!
  message: String!
}
```

---

## 3. `GQL-*` Validator Rule Catalog (`validate_graphql_bff.py`)

| Code | Severity | Anti-Pattern Detected | Production Impact | Fix |
| :--- | :--- | :--- | :--- | :--- |
| `GQL-NPLUS1-001` | `CRITICAL` | Direct HTTP / gRPC / `fetch` / `axios` / `DaprClient` / `invoker.invoke` call inside a nested GraphQL field resolver (Python, TS Apollo/Yoga/Pothos, Go `gqlgen`) | Triggers `N+1` downstream RPC storms (`50` parent items = `51` network calls) | Batch through a request-scoped `DataLoader` (`context.loader.load(self.id)`) |
| `GQL-CACHE-001` | `CRITICAL` | Module-level / singleton `DataLoader(...)` or `dataloadgen.NewLoader(...)` shared across HTTP requests | Leaks cached user/tenant records across concurrent requests and serves stale data forever | Instantiate `DataLoader` (`max_batch_size=100`) inside per-request `context_getter` / `Scoped` DI |
| `GQL-SEC-001` | `CRITICAL` | GraphQL server (`strawberry.Schema`, `ApolloServer`, `createYoga`, `AddGraphQLServer`, `gqlgen`) missing depth/complexity limits, or unguarded `introspection: true` | Recursive nested queries, `100x` alias amplification DoS, or schema reconnaissance in production | Add `QueryDepthLimiter` / `depthLimit(8)` / `maxDepth` / `AddMaxExecutionDepthRule(8)` / `FixedComplexityLimit(1000)` and guard `introspection` by `NODE_ENV` |
| `GQL-SCHEMA-001` | `WARNING` | Monetary field (`price`, `balance`, `amount`, `total`, `fee`) typed as `Float` in `.graphql` | IEEE-754 binary floating-point rounding corrupts financial totals | Use `Money` (`Decimal!` + `CurrencyCode!`) or integer minor units (`amountCents: Int!`) |
| `GQL-SCHEMA-002` | `WARNING` | Unbounded entity list field (`orders: [Order!]!`) without pagination arguments | Single query can pull 50,000 child records and OOM the BFF | Use Relay Cursor Connections (`first: Int = 20, after: String`: `OrderConnection!`) |
| `GQL-SCHEMA-003` | `CRITICAL` | `@oneOf` `input` object declares a non-null (`!`) field or default value (`=`) | Violates the September 2025 GraphQL spec; schema compilation rejects the input object | Make every `@oneOf` input field nullable with no default values |
| `GQL-ACL-001` | `WARNING` | Leaky snake_case / legacy DB abbreviation (`cust_num`, `acct_state_cd`, `first_nm`, `bal_cents`) in `.graphql` SDL | Couples frontend/partner apps permanently to legacy database schemas | Expose clean camelCase domain names and translate inside ACL mappers |
| `GQL-FED-001` | `CRITICAL` | Federation `@key(fields: "...")` references a field missing from the `type` body | Supergraph composition (`rover` / `wgc` / Fusion `.far`) fails at build time | Declare every `@key` field explicitly inside the `type` |
| `GQL-FED-002` | `WARNING` | `connect/v0.4` paired with `federation < v2.14`, or bare `": \"@odata...\""` string literal in `selection:` | `rover supergraph compose` fails below Federation `2.14.1`, and bare `"@odata.nextLink"` returns a constant string in `v0.4` | Link `federation/v2.14` (`federation_version: =2.14.1`, Router `v2.15.0+`) and use `$."@odata.nextLink"` |
| `GQL-I18N-001` | `WARNING` | Localized HTTP caching missing `Vary: Accept-Language` when reading `Accept-Language` header | CDN/HTTP caches serve one user's language (`fr-CA`) to another (`en-US`) | Pass explicit `locale: Locale!` query variable or set `Vary: Accept-Language` |
