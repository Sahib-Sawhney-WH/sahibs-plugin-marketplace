---
description: "Build pure Semantic Anti-Corruption Layer (ACL) mappers for bidirectional field renaming, structural reshaping, Money/Enum normalization, and two-way Saga mutations"
argument-hint: "[domain-or-schema-path]"
---

# `/graphql-bridge:acl` - Semantic Anti-Corruption Layer Mappers

Execute this procedural checklist to build pure, unit-tested GraphQL Anti-Corruption Layer (`ACL`) mappers:

1. [ ] **Load ACL Conventions**: Read `${CLAUDE_PLUGIN_ROOT}/skills/graphql-semantic-acl-and-mutations/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/graphql-bridge-shared/references/translation-patterns-and-rules.md`.
2. [ ] **Inventory Downstream Payloads**: List raw CRM, ERP, OData/Dataverse, or Billing column names (`cust_num`, `first_nm`, `acct_state_cd`, `bal_cents`, `statecode`) for `$ARGUMENTS`.
3. [ ] **Map Canonical Domain Vocabulary (`GQL-ACL-001`)**:
   - Prefix opaque Relay `Node` IDs (`cli_8492`, `ord_301`) so internal primary keys never leak.
   - Reshape flat legacy columns into clean camelCase domain objects (`fullName`, `address: Address!`).
4. [ ] **Normalize Scalars & Enums (`GQL-SCHEMA-001`, `GQL-SCHEMA-003`)**:
   - Convert integer minor units + ISO-4217 codes into `Money { amount: Decimal!, amountMinor: Int!, currency: CurrencyCode! }` (never `Float`).
   - Map magic status integers into explicit GraphQL `enum` values and nullable `@oneOf` lookup inputs.
5. [ ] **Apply Selection-Set Projection & Saga Writes**:
   - Resolve secondary backend fields lazily through dedicated request-scoped `DataLoader`s (`max_batch_size=100`).
   - Require `idempotencyKey: ID!`, return `UserError` payloads, and orchestrate multi-system writes via Dapr Workflows / Sagas.
6. [ ] **Verify Zero Findings**: Run `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-review-and-validate/scripts/validate_graphql_bff.py" .` and add unit tests for both read and write ACL mappers.
