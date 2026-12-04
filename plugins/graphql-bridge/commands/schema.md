---
description: "Design canonical GraphQL SDL schemas with Relay Node IDs, Money types, @oneOf inputs, UserError payloads, and Cursor Connections"
argument-hint: "[schema-file-or-domain]"
---

# `/graphql-bridge:schema` - Canonical Domain Schema Design

Execute this procedural checklist to design clean, spec-compliant `.graphql` SDL contracts:

1. [ ] **Load Canonical SDL Primitives**: Read `${CLAUDE_PLUGIN_ROOT}/skills/graphql-semantic-acl-and-mutations/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/graphql-bridge-shared/references/translation-patterns-and-rules.md`.
2. [ ] **Establish Global Identity & Clean Naming (`GQL-ACL-001`)**:
   - Implement `interface Node { id: ID! }` with prefixed opaque IDs (`cli_8492`) and camelCase domain vocabulary (never `cust_num`, `acct_state_cd`, `bal_cents`).
3. [ ] **Enforce Exact Financial & Temporal Scalars (`GQL-SCHEMA-001`)**:
   - Declare `scalar DateTime`, `scalar Decimal`, `scalar CurrencyCode`, and `type Money { amount: Decimal!, amountMinor: Int!, currency: CurrencyCode! }` - never use `Float` for money.
4. [ ] **Model `@oneOf` Inputs & Bounded Connections (`GQL-SCHEMA-002`, `GQL-SCHEMA-003`)**:
   - Use September 2025 spec `@oneOf` input objects for polymorphic lookups, keeping every field nullable without default values.
   - Wrap all entity collections in Relay Cursor Connections (`first: Int = 20, after: String`: `*Connection!`).
5. [ ] **Standardize Mutation Payloads & Uploads**:
   - Return typed `*Payload { ..., userErrors: [UserError!]! }` and use pre-signed `PUT` URL mutations instead of `scalar Upload`.
6. [ ] **Validate SDL**: Run `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-review-and-validate/scripts/validate_graphql_bff.py" ${ARGUMENTS:-.}` and confirm zero findings.
