---
description: "Model Zanzibar-style Relationship-Based Access Control (OpenFGA .fga or SpiceDB) with atomic tuple synchronization"
---

# `/auth-zerotrust:openfga` - Relationship-Based Access Control (`OpenFGA`)

Design and validate a Zanzibar-style ReBAC authorization model in `$ARGUMENTS` using `${CLAUDE_PLUGIN_ROOT}/skills/auth-rebac-openfga-and-spicedb/SKILL.md`:

## Modeling Checklist

- [ ] **1. Define Type & Concentric Relation Hierarchy**:
  - Declare `user`, `organization`, `team`, and domain resource types in OpenFGA (`schema 1.1`/`1.2`) or SpiceDB using concentric inheritance (`define editor: [user] or owner or admin from org`, `define viewer: [user, team#member] or editor`).
- [ ] **2. Eliminate Unbounded Wildcards & Undeclared Types (`AUTH-FGA-001`)**:
  - Ensure every `[type]`, `[type#relation]`, and `[type with condition]` reference resolves to a declared type, and restrict `[user:*]` exclusively to intentionally public anonymous relations.
- [ ] **3. Wire Transactional Outbox Tuple Lifecycle**:
  - Emit tuple writes and deletes inside the same database transaction as entity create, transfer, and delete operations so deleted resources never leave orphaned permission tuples.
- [ ] **4. Integrate `Check`, Consistency Tokens & Listing Queries**:
  - Enforce fail-closed `Check(user, relation, object)` in API middleware, pass consistency tokens (`HIGHER_CONSISTENCY` / `ZedToken`) after ACL writes, and pair `ListObjects` with tenant-scoped DB queries.
- [ ] **5. Verify `.fga` Schema & Tuple Tests**:
  - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-abac-opa-and-cedar/scripts/check_authz_model.py" .` (plus `.fga.yaml` model assertions) and confirm zero `AUTH-FGA-001` findings.
