# GraphQL Bridge Plugin Compatibility (`v1.0.3`)

Targets **GraphQL September 2025 Spec (including finalized `@oneOf` Input Objects)**, **Apollo Federation `v2.7`-`v2.14+`**, **Apollo Connectors (`connect/v0.4`, requiring `federation_version >= 2.14.1` & Apollo Router `v2.15.0+` - experimental in Router `v2.15.x`, GA in `v2.16+`; use `connect/v0.3` + `federation/v2.12` on Router `v2.12`-`v2.14`)**, **WunderGraph Cosmo**, **HotChocolate 15 / Fusion**, and **CNCF Dapr (`v1.19+`)**.

| Ecosystem | Recommended Stack | Avoid |
| :--- | :--- | :--- |
| **Python 3.10+** | `strawberry-graphql[fastapi]>=0.240`, `DataLoader` in `context_getter`, `dapr.aio.clients` | Per-row HTTP/Dapr calls in `@strawberry.field`, module-global `DataLoader` |
| **.NET 8 / 9 / 10** | `HotChocolate.AspNetCore>=15`, `HotChocolate.Fusion`, GreenDonut `[DataLoader]`, `Dapr.Client` | Missing `.AddMaxExecutionDepthRule(...)`, `Float` money fields |
| **TypeScript / Router** | `Apollo Router` (`@source`/`@connect`), `WunderGraph Cosmo` (`wgc`), `Pothos` / `Apollo Server 4` | Top-level `new DataLoader(...)`, unauthenticated production introspection |
| **Go 1.22+** | `github.com/99designs/gqlgen`, `vikstrous/dataloadgen` | Unbounded entity array fields without Relay Connections |
