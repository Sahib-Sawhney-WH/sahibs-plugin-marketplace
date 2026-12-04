---
name: graphql-translation-planner
description: "Plan GraphQL Protocol Translation BFFs, Semantic Anti-Corruption Layers (ACL), Federation v2 supergraphs, Dapr microservice bridges, and i18n Localization using plan_graphql_translation.py."
---

# GraphQL Translation & Anti-Corruption Architecture Planner

Turn heterogeneous backend landscapes (REST/OpenAPI, gRPC, OData/Dataverse, legacy ERP/SOAP, Dapr microservices, and localized content stores) into a cohesive GraphQL gateway or federated supergraph plan.

## References
- **Topology comparison & canonical SDL primitives**: [translation-patterns-and-rules.md](../graphql-bridge-shared/references/translation-patterns-and-rules.md)
- **Verified version floors & forbidden anti-patterns**: [version-matrix-and-forbidden-patterns.md](../graphql-bridge-shared/references/version-matrix-and-forbidden-patterns.md)

---

## Automated Translation Planner CLI

Run `scripts/plan_graphql_translation.py` to generate a tailored architecture recommendation, canonical-to-downstream ACL mapping table, Dapr component wiring, and starter `.graphql` SDL:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/plan_graphql_translation.py" \
  --sources crm:rest,billing:grpc,erp:legacy,inventory:dapr \
  --runtime python-strawberry \
  --dapr --i18n --emit-dir ./graphql-bff-plan
```

## Architectural Decision Workflow

1. **Classify Which Translation Layers Are Needed**:
   - **Protocol Translation Only** (clean REST/gRPC backends): Prefer **Apollo Connectors (`@source`/`@connect`)** or **WunderGraph Cosmo gRPC subgraphs** to avoid maintaining custom glue servers.
   - **Protocol + Heavy Semantic ACL + Two-Way Mutations** (mismatched CRM `cust_num`, ERP `acct_state_cd`, Billing `bal_cents`, Dataverse `accountid`): Build a **Code-First BFF / Subgraph** (`Strawberry` Python, `HotChocolate 16` .NET with `.far` + `schema-settings.json`, `Pothos` TypeScript, or `gqlgen` Go) backed by **Dapr Service Invocation** (reads) and **Dapr Durable Workflows** (multi-system compensating writes).
   - **Human-Language Localization (`i18n`)**: Keep core domain services single-locale and resolve translations via a **SHA-256 `translatableContentDigest`** Localization subgraph / `DataLoader` + Dapr State cache.
2. **Enforce Batch Endpoints Downstream**:
   - A GraphQL BFF is only as fast as its batch contracts. Ensure every downstream REST/gRPC/Dapr service exposes a batch lookup (`POST /v1/orders:batchGet` or `GET /v1/orders?ids=...`) so `DataLoader` (`max_batch_size=100`) collapses `N` parent entities into **1** downstream call.
