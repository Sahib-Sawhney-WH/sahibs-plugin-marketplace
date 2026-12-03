---
name: graphql-semantic-acl-and-mutations
description: "Design Domain-Driven GraphQL Anti-Corruption Layers (ACL) with canonical entity/field renaming, structural reshaping, Money/Enum/Global-ID normalization, @oneOf inputs, UserError payloads, and two-way Saga mutations."
---

# Semantic Schema Translation & Anti-Corruption Layers (`ACL`)

Shield frontend, mobile, and partner consumers from legacy ERP, CRM, and billing schema inconsistencies using pure bidirectional Anti-Corruption Layer mappers.

## Reference
- **Canonical SDL types (`Node`, `Money`, `@oneOf`, `UserError`) & `GQL-ACL-001`**: [translation-patterns-and-rules.md](../graphql-bridge-shared/references/translation-patterns-and-rules.md)

---

## The 4 Semantic Translation Operations

| Operation | Read Path (Downstream -> GraphQL) | Write Path (GraphQL Mutation -> Downstream) |
| :--- | :--- | :--- |
| **1. Rename** | CRM `cust_num: "8492"` + Billing `payer_ref: "8492"` -> `Client.id: "cli_8492"` | Strip `"cli_"` prefix -> map to `cust_num` for CRM and `payer_ref` for Billing |
| **2. Reshape** | Join `first_nm` + `last_nm` -> `fullName`; group `addr_ln1`, `postal_cd` -> `address: Address!` | Accept structured `AddressInput` (or `givenName`/`familyName`) -> flatten back into legacy columns |
| **3. Normalize** | Map `acct_state_cd: 2` -> `AccountStatus.ACTIVE`; `bal_cents: 14550` + `iso_curr: "840"` -> `Money { amount: "145.50", currency: USD }`; Unix epoch -> ISO-8601 `DateTime` | Map enum `ACTIVE` -> `2`, `MoneyInput` -> minor-unit integer `14550` + ISO `"840"` |
| **4. Split & Compensate** | Stitch fields lazily per requested GraphQL selection set (`info.selected_fields`) so unqueried backends are never called! | Require `idempotencyKey: ID!` and execute multi-system writes inside a **Dapr Workflow** / Saga with compensating rollback activities |

---

## Selection-Set Projection Rule (Don't Call What Wasn't Asked!)

Never eagerly call `CRM` + `ERP` + `Billing` inside the root `client(id)` resolver if the client query only asked for `{ client(id: "cli_8492") { id fullName } }`!
- Put `CRM` fields on `Client` root, and attach `balance` (`Billing`) and `erpStatus` (`ERP`) as **dedicated `@strawberry.field` / `[BindMember]` field resolvers** backed by `DataLoader`s so GraphQL's execution engine **only** invokes `Billing` when `balance` is actually in the query selection set.
