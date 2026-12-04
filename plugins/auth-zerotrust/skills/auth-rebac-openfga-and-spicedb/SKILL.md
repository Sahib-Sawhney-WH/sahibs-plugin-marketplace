---
name: auth-rebac-openfga-and-spicedb
description: "Model Zanzibar-style Relationship-Based Access Control (OpenFGA .fga & SpiceDB) for multi-tenant orgs, folders, documents, and team hierarchies with atomic tuple lifecycle."
---

# Fine-Grained ReBAC (`OpenFGA` & `SpiceDB`)

Model hierarchical permissions (`organization -> team -> folder -> document`) cleanly without SQL `JOIN` explosions or orphaned access tuples.

## References
- **Defense-in-depth PostgreSQL `FORCE ROW LEVEL SECURITY` blueprint**: [obo-passkeys-and-postgres-rls-blueprints.md](../auth-entra-id-and-obo/references/obo-passkeys-and-postgres-rls-blueprints.md)
- **`AUTH-FGA-001` rule catalog**: [claims-and-rule-catalog.md](../auth-zerotrust-shared/references/claims-and-rule-catalog.md)

---

## 1. Clean OpenFGA (`schema 1.1`) Blueprint (`AUTH-FGA-001`)

```text
model
  schema 1.1

type user

type organization
  relations
    define admin: [user]
    define member: [user] or admin

type document
  relations
    define org: [organization]
    define owner: [user]
    define editor: [user] or owner or admin from org
    define viewer: [user, user with non_expired_grant] or editor or member from org

condition non_expired_grant(now: timestamp, expires_at: timestamp) {
  now < expires_at
}
```

## 2. Operational Consistency & Multi-Tenant Safeguards

1. **Transactional Outbox Tuple Sync**: Write and delete relationship tuples inside the same database transaction (via transactional outbox) as resource creation, transfer, and deletion so deleted objects never retain stale tuples.
2. **Post-Write Consistency**: Supply `HIGHER_CONSISTENCY` (OpenFGA) or `ZedToken` (`at_least_as_fresh` in SpiceDB) on reads immediately following permission changes to prevent the Zanzibar new-enemy problem.
3. **Database Layer Defense-in-Depth**: Pair `ListObjects` / `Check` calls with PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on underlying tables.

```bash
python "${CLAUDE_SKILL_DIR}/../auth-abac-opa-and-cedar/scripts/check_authz_model.py" model.fga
```
