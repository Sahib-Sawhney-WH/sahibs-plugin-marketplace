---
name: auth-rebac-openfga-and-spicedb
description: "Model Zanzibar-style Relationship-Based Access Control (OpenFGA .fga & SpiceDB) for multi-tenant orgs, folders, documents, and team hierarchies with atomic tuple lifecycle."
---

# Fine-Grained ReBAC (`OpenFGA` & `SpiceDB`)

Model hierarchical permissions (`organization -> team -> folder -> document`) cleanly without SQL `JOIN` explosions.

---

## Clean OpenFGA (`schema 1.1`) Blueprint (`AUTH-FGA-001`)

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
    define viewer: [user] or editor or member from org
```

Validate `.fga` type and relation integrity locally with:
```bash
python "${CLAUDE_SKILL_DIR}/../auth-abac-opa-and-cedar/scripts/check_authz_model.py" model.fga
```
