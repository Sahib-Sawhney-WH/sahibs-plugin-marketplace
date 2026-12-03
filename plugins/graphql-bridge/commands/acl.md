---
description: "Build pure Semantic Anti-Corruption Layer (ACL) mappers for bidirectional field renaming, structural reshaping, Money/Enum normalization, and two-way Saga mutations"
---

# `/graphql-bridge:acl` - Semantic Anti-Corruption Layer Mappers

Scaffold unit-tested read/write ACL mappers using `skills/graphql-semantic-acl-and-mutations/SKILL.md` so legacy CRM/ERP/Billing column quirks (`cust_num`, `acct_state_cd`, `bal_cents`) never leak into GraphQL types.
