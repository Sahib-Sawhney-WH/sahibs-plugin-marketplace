---
name: graphql-federation-and-evolution
description: "Architect Apollo Federation v2 (@key, @shareable, @external, @override, Apollo Connectors @source/@connect), WunderGraph Cosmo gRPC subgraphs, HotChocolate 16 Fusion (.far), and Relay Cursor pagination."
---

# Supergraph Federation (`v2`), Router Translation & Strangler Migrations

Scale GraphQL translation from a single BFF into domain-owned subgraphs without breaking mobile or partner clients.

## Reference
- **Verified spec/library version matrix & forbidden patterns**: [version-matrix-and-forbidden-patterns.md](../graphql-bridge-shared/references/version-matrix-and-forbidden-patterns.md)

---

## 1. Incremental Strangler-Fig Migration With `@override`

Migrate fields off a legacy Anti-Corruption subgraph (`legacy-erp-subgraph`) onto a new Dapr/gRPC microservice subgraph (`modern-billing-subgraph`) with **zero client query changes**:

```graphql
extend schema
  @link(url: "https://specs.apollo.dev/federation/v2.14", import: ["@key", "@override"])

type Client @key(fields: "id") {
  id: ID!
  balance: Money! @override(from: "legacy-erp-subgraph")
}
```
 *(Federation v2.7+ also supports progressive `@override(from: "legacy-erp-subgraph", label: "percent(10)")` canary traffic shifting at the Router!)*

## 2. Declarative REST / OData-to-GraphQL With Apollo Connectors (`connect/v0.4`)

When a downstream REST or OData service needs protocol + JSON field-rename translation with **zero server code**, pair **`connect/v0.4`** with **`federation/v2.14`** (`federation_version: =2.14.1` or later in `supergraph.yaml`, running on **Apollo Router `v2.15.0+`**):

```graphql
extend schema
  @link(url: "https://specs.apollo.dev/federation/v2.14", import: ["@key"])
  @link(url: "https://specs.apollo.dev/connect/v0.4", import: ["@source", "@connect"])
  @source(
    name: "crm"
    http: { baseURL: "http://localhost:3500/v1.0/invoke/crm-service/method/v1" }
  )

type ClientConnection {
  nodes: [Client!]!
  nextLink: String
}

type Query {
  clients(first: Int = 20): ClientConnection!
    @connect(
      source: "crm"
      http: {
        GET: "/customers"
        queryParams: { "$top": $args.first }
      }
      selection: """
      nodes: value {
        id: cust_num
        firstName: first_nm
        lastName: last_nm
      }
      nextLink: $."@odata.nextLink"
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

> **Critical `connect/v0.4` Rollout, Version Floor & OData Rule (`GQL-FED-002`)**:
> 1. **Version Floor & Experimental-to-GA Status**: `connect/v0.4` requires `federation_version: =2.14.1` (or newer) in `supergraph.yaml` and **Apollo Router `v2.15.0+`**. Note that `connect/v0.4` debuted as **experimental** in Router `v2.15.0` (and is still listed as experimental in some `v2.15` requirements tables before reaching GA in Router `v2.16+`); if your platform disallows experimental Router specs on `v2.15.x` or runs Router `v2.12`-`v2.14`, target stable **`connect/v0.3`** with `federation/v2.12` instead.
> 2. **Quoted Keys Are String Literals in `v0.4`**: `connect/v0.4` unified `selection:` with JSON grammar, so a bare quoted string on the right-hand side (`nextLink: "@odata.nextLink"` or `currency: "USD"`) returns that **constant literal text**, NOT the upstream JSON property! To extract OData / special-character keys (`@odata.nextLink`, `@odata.count`, `statecode@OData.Community.Display.V1.FormattedValue`), always prefix with **`$.`** (`nextLink: $."@odata.nextLink"`), and run Apollo's `connect-migrate` tool when upgrading `v0.3 -> v0.4`.

## 3. WunderGraph Cosmo gRPC Subgraphs & HotChocolate 16 Fusion (`.far`)

- **WunderGraph Cosmo gRPC Subgraphs**: Compile subgraph SDL straight into a `.proto` contract (`wgc grpc-service generate`) so Go/.NET/Rust microservices implement native gRPC batch RPCs (`LookupClientById`) while the Cosmo Router handles GraphQL parsing, validation, and Federation v2 query planning at the edge.
- **HotChocolate 16 / Fusion 16 (`.NET 8/9/10`, Fusion v2)**:
  - Subgraphs configure transport and schema metadata in **`schema-settings.json`** (replacing Fusion 15's legacy `subgraph-config.json`).
  - Compose subgraphs into a **`.far` (Fusion Archive)** package (`./gateway.far`) and serve via `builder.Services.AddFusionGatewayServer().ConfigureFromFile("./gateway.far")` with cost and depth governance.
  - **Rolling v15 -> v16 Migration**: Run `dnx ChilliCream.Nitro.CommandLine fusion migrate subgraph-config` to upgrade `subgraph-config.json` to `schema-settings.json`. Publish legacy `.fgp` alongside `.far` **only** during rolling gateway cutovers from Hot Chocolate 15 to 16, then drop `.fgp`.

## 4. Non-Breaking Evolution Rules (`GQL-SCHEMA-002`, `GQL-SCHEMA-003`, `GQL-FED-001`)
- Never remove or rename a live field or enum value directly; mark `@deprecated(reason: "Use Client.balance instead")` until operation telemetry confirms `0` callers.
- Always wrap list relationships in Relay Cursor Connections (`edges { cursor node } pageInfo { hasNextPage endCursor }`).
- In GraphQL `@oneOf` input objects (September 2025 Spec), every field MUST be nullable (no `!`) and MUST NOT declare default values (`=`).
