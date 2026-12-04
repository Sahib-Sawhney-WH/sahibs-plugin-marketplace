# GraphQL Bridge - Protocol Translation, Semantic ACL, Dapr BFF & i18n Plugin (`v1.1.0`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**GraphQL Protocol Translation, Domain-Driven Anti-Corruption Layers (`ACL`), Supergraph Federation (`v2`), Dapr-Backed BFFs & `i18n` Localization** plugin for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, and GitHub Copilot**.

Covers all three pillars of GraphQL translation in microservices:
1. **Protocol Translation**: Bridging GraphQL queries, mutations, and `graphql-transport-ws` subscriptions to **Dapr Service Invocation** (lifespan-shared `DaprClient` + `max_batch_size=100` `DataLoader`), **REST/OpenAPI** (`Apollo Connectors @connect`), **gRPC** (`WunderGraph Cosmo`), **OData/Dataverse**, **HotChocolate 16 Fusion (`.far` + `schema-settings.json`)**, and **Dapr Durable Workflows**.
2. **Semantic / Schema Translation (`ACL`)**: Bidirectional field renaming, structural reshaping, `Money`/`Enum`/opaque Relay ID normalization, Sept 2025 `@oneOf` polymorphic inputs, pre-signed object-storage URL uploads, `UserError` payloads, and compensating multi-system mutations.
3. **Language Localization (`i18n`)**: Centralized translation microservices using SHA-256 `translatableContentDigest` staleness detection, BCP-47 fallback chains, and batched `DataLoader` caching.

---

## Installation

```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install graphql-bridge@sahibs-plugin-marketplace

# Or via Universal Skills CLI
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/graphql-bridge
```

---

## What's Inside (`v1.1.0`)

- **9 Modular Skills + Reference Library**: `graphql-translation-planner`, `graphql-protocol-and-dapr-bff` (full Strawberry, HotChocolate 16 `.far`, TypeScript Pothos, Go `gqlgen`, `graphql-transport-ws` Subscriptions, pre-signed uploads & deterministic `N+1` query-count testing blueprints), `graphql-semantic-acl-and-mutations`, `graphql-dataloader-and-performance`, `graphql-federation-and-evolution`, `graphql-i18n-localization`, `graphql-security-and-governance`, `graphql-review-and-validate`, and `graphql-bridge-shared` (verified version matrix + forbidden patterns).
- **10 Procedural Slash Commands**: `/graphql-bridge:plan`, `/graphql-bridge:schema`, `/graphql-bridge:acl`, `/graphql-bridge:dapr`, `/graphql-bridge:dataloader`, `/graphql-bridge:federation`, `/graphql-bridge:i18n`, `/graphql-bridge:security`, `/graphql-bridge:audit`, `/graphql-bridge:strangler`.
- **5 Specialized Subagents**: `graphql-acl-architect`, `dapr-graphql-integrator`, `federation-router-engineer`, `dataloader-performance-auditor`, `graphql-i18n-specialist`.
- **CLI Planner & Polyglot Guardrail Hook**: `plan_graphql_translation.py`, `validate_graphql_bff.py` (`.graphql`/`.gql` + Python/TS Apollo/Yoga/Pothos/C#/Go static checks), and `hooks/post-edit-guardrail.mjs`.
