---
description: "Design Apollo Federation v2 subgraphs, declarative @source/@connect REST connectors, WunderGraph Cosmo gRPC subgraphs, or HotChocolate 16 Fusion (.far) gateways"
argument-hint: "[subgraph-or-gateway-dir]"
---

# `/graphql-bridge:federation` - Supergraph Federation `v2`, Connectors & Fusion `16`

Execute this procedural checklist to architect or upgrade federated GraphQL subgraphs and routers:

1. [ ] **Load Federation & Version Floor Guidance**: Read `${CLAUDE_PLUGIN_ROOT}/skills/graphql-federation-and-evolution/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/graphql-bridge-shared/references/version-matrix-and-forbidden-patterns.md`.
2. [ ] **Validate Entity Keys & Reference Batching (`GQL-FED-001`, `GQL-NPLUS1-001`)**:
   - Declare explicit `@key(fields: "...")` keys present on each entity `type`, and resolve `__resolveReference` via a request-scoped `DataLoader` (`max_batch_size=100`).
3. [ ] **Configure Router Protocol Translation**:
   - **Apollo Connectors (`connect/v0.4`)**: Pair with `federation/v2.14` (`federation_version >= 2.14.1`, Router `v2.15.0+` - experimental in `v2.15.x`, GA in `v2.16+`; use `connect/v0.3` + `federation/v2.12` on `v2.12`-`v2.14`). Prefix `@`-keys with `$.` (`nextLink: $."@odata.nextLink"`, `GQL-FED-002`).
   - **WunderGraph Cosmo gRPC**: Generate `.proto` contracts via `wgc grpc-service generate` for high-throughput Protobuf subgraphs.
   - **Hot Chocolate 16 / Fusion 16**: Author subgraph `schema-settings.json` (migrate legacy `subgraph-config.json` via `dnx ChilliCream.Nitro.CommandLine fusion migrate subgraph-config`) and load `./gateway.far` (keep `.fgp` side-by-side only during rolling v15->v16 cutovers).
4. [ ] **Enforce Non-Breaking Evolution (`GQL-SCHEMA-002`, `GQL-SCHEMA-003`)**:
   - Paginate entity collections with Relay Connections, keep `@oneOf` inputs nullable without defaults, and migrate fields via `@deprecated(reason: "...")` + `@override`.
5. [ ] **Run Composition & Static Audit**:
   - Compose (`rover supergraph compose`, `wgc`, or `fusion compose -p ./gateway.far`).
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-review-and-validate/scripts/validate_graphql_bff.py" ${ARGUMENTS:-.}` until zero findings remain.
