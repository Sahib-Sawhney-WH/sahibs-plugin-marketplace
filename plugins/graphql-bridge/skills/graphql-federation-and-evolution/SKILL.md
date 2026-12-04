---
name: graphql-federation-and-evolution
description: "Architect Apollo Federation v2 (@key, @shareable, @external, @override, Apollo Connectors @source/@connect), WunderGraph Cosmo gRPC subgraphs, HotChocolate Fusion, and Relay Cursor pagination."
---

# Supergraph Federation (`v2`), Router Translation & Strangler Migrations

Scale GraphQL translation from a single BFF into domain-owned subgraphs without breaking mobile or partner clients.

---

## 1. Incremental Strangler-Fig Migration With `@override`

Migrate fields off a legacy Anti-Corruption subgraph (`legacy-erp-subgraph`) onto a new Dapr/gRPC microservice subgraph (`modern-billing-subgraph`) with **zero client query changes**:

```graphql
extend schema
  @link(url: "https://specs.apollo.dev/federation/v2.7", import: ["@key", "@override"])

type Client @key(fields: "id") {
  id: ID!
  balance: Money! @override(from: "legacy-erp-subgraph")
}
```
 *(Federation v2.7+ also supports progressive `@override(from: "legacy-erp-subgraph", label: "percent(10)")` canary traffic shifting at the Router!)*

## 2. Declarative REST-to-GraphQL With Apollo Connectors (`connect/v0.4` GA)

When a downstream REST service needs protocol + JSON field-rename translation with **zero server code**, use Apollo Connectors `v0.4` (`@connect` directly on the `@key` entity type for federated entity resolution):

```graphql
extend schema
  @link(url: "https://specs.apollo.dev/federation/v2.12", import: ["@key"])
  @link(url: "https://specs.apollo.dev/connect/v0.4", import: ["@source", "@connect"])
  @source(
    name: "crm"
    http: { baseURL: "http://localhost:3500/v1.0/invoke/crm-service/method/v1" }
  )

type Query {
  client(id: ID!): Client
    @connect(
      source: "crm"
      http: { GET: "/customers/{$args.id}" }
      selection: """
      id: cust_num
      firstName: first_nm
      lastName: last_nm
      """
    )
}

type Client
  @key(fields: "id")
  @connect(
    source: "crm"
    http: { GET: "/customers/{$this.id}" }
    selection: """
    id: cust_num
    firstName: first_nm
    lastName: last_nm
    """
  ) {
  id: ID!
  firstName: String!
  lastName: String!
}
```

## 3. WunderGraph Cosmo gRPC Subgraphs & HotChocolate Fusion

- **WunderGraph Cosmo gRPC Subgraphs**: Compile subgraph SDL straight into a `.proto` contract (`wgc grpc-service generate`) so Go/.NET/Rust microservices implement native gRPC batch RPCs (`LookupClientById`) while the Cosmo Router handles GraphQL parsing, validation, and Federation v2 query planning at the edge.
- **HotChocolate Fusion (`.NET 8/9/10`)**: Compose distributed `.NET` and OpenAPI/gRPC subgraphs via `dotnet fusion compose` and serve the unified supergraph through `builder.Services.AddFusionGatewayServer().ConfigureFromFile("./gateway.fgp")` with request-level cost and depth enforcement.

## 4. Non-Breaking Evolution Rules (`GQL-SCHEMA-002`, `GQL-SCHEMA-003`, `GQL-FED-001`)
- Never remove or rename a live field or enum value directly; mark `@deprecated(reason: "Use Client.balance instead")` until operation telemetry confirms `0` callers.
- Always wrap list relationships in Relay Cursor Connections (`edges { cursor node } pageInfo { hasNextPage endCursor }`).
- In GraphQL `@oneOf` input objects (September 2025 Spec), every field MUST be nullable (no `!`) and MUST NOT declare default values (`=`).
