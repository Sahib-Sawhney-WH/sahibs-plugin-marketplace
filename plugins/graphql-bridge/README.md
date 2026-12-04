# GraphQL Bridge - Protocol Translation, Semantic ACL, Dapr BFF & i18n Plugin (`v1.0.1`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**GraphQL Protocol Translation, Domain-Driven Anti-Corruption Layers (`ACL`), Supergraph Federation (`v2`), Dapr-Backed BFFs & `i18n` Localization** plugin for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, and GitHub Copilot**.

Covers all three pillars of GraphQL translation in microservices:
1. **Protocol Translation**: Bridging GraphQL queries, mutations, and subscriptions to **Dapr Service Invocation**, **REST/OpenAPI** (`Apollo Connectors @connect`), **gRPC** (`WunderGraph Cosmo`), **OData/Dataverse**, and **Dapr Durable Workflows**.
2. **Semantic / Schema Translation (`ACL`)**: Bidirectional field renaming, structural reshaping, `Money`/`Enum`/opaque Relay ID normalization, `@oneOf` polymorphic inputs, `UserError` payloads, and compensating multi-system mutations.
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

## What's Inside (`v1.0.1`)

- **9 Modular Skills**: `graphql-translation-planner`, `graphql-protocol-and-dapr-bff`, `graphql-semantic-acl-and-mutations`, `graphql-dataloader-and-performance`, `graphql-federation-and-evolution`, `graphql-i18n-localization`, `graphql-security-and-governance`, `graphql-review-and-validate`, and `graphql-bridge-shared`.
- **10 Slash Commands**: `/graphql-bridge:plan`, `/graphql-bridge:schema`, `/graphql-bridge:acl`, `/graphql-bridge:dapr`, `/graphql-bridge:dataloader`, `/graphql-bridge:federation`, `/graphql-bridge:i18n`, `/graphql-bridge:security`, `/graphql-bridge:audit`, `/graphql-bridge:strangler`.
- **5 Specialized Subagents**: `graphql-acl-architect`, `dapr-graphql-integrator`, `federation-router-engineer`, `dataloader-performance-auditor`, `graphql-i18n-specialist`.
- **CLI Planner & Guardrail Hook**: `plan_graphql_translation.py`, `validate_graphql_bff.py`, and `hooks/post-edit-guardrail.mjs`.
