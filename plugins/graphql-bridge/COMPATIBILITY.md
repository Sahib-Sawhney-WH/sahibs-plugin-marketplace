# GraphQL Bridge Plugin Compatibility (`v1.1.0`)

Targets **GraphQL September 2025 Spec (including finalized `@oneOf` Input Objects)**, **Apollo Federation `v2.7`-`v2.14+`**, **Apollo Connectors (`connect/v0.4`, requiring `federation_version >= 2.14.1` & Apollo Router `v2.15.0+` - experimental in Router `v2.15.x`, GA in `v2.16+`; use `connect/v0.3` + `federation/v2.12` on Router `v2.12`-`v2.14`)**, **WunderGraph Cosmo**, **HotChocolate 16 / Fusion 16 (`.far` Fusion Archive + `schema-settings.json`)**, and **CNCF Dapr (`v1.19+`)**.

| Ecosystem | Recommended Stack | Avoid |
| :--- | :--- | :--- |
| **Python 3.10+** | `strawberry-graphql[fastapi]>=0.240`, lifespan-shared `dapr.aio.clients.DaprClient` (`app.state.dapr_client`), `DataLoader(..., max_batch_size=100)` in `GraphQLContext` | Per-row HTTP/Dapr calls or `async with DaprClient()` per resolver, module-global `DataLoader` |
| **.NET 8 / 9 / 10** | `HotChocolate.AspNetCore>=16`, `HotChocolate.Fusion>=16` (`.far` Fusion Archive + `schema-settings.json`), GreenDonut `[DataLoader]`, `Dapr.Client` | Legacy Fusion 15 `.fgp` / `subgraph-config.json` (except side-by-side during rolling v15->v16 cutovers), missing `.AddMaxExecutionDepthRule(...)`, `Float` money fields |
| **TypeScript / Router** | `Apollo Router` (`@source`/`@connect`), `WunderGraph Cosmo` (`wgc`), `@pothos/core>=4` / `@apollo/server>=4.11` / `graphql-yoga>=5.6`, `graphql-ws` (`graphql-transport-ws`) | Top-level `new DataLoader(...)`, per-row `fetch`/`axios`/`daprClient.invoker.invoke` in field resolvers, missing `depthLimit`/`maxDepth`, unguarded `introspection: true`, multipart `Upload` |
| **Go 1.22+** | `github.com/99designs/gqlgen>=v0.17.55`, `vikstrous/dataloadgen` (`WithBatchCapacity(100)`), `github.com/dapr/go-sdk` | Package-global `dataloadgen.NewLoader`, missing `FixedComplexityLimit`, unbounded entity array fields without Relay Connections |
