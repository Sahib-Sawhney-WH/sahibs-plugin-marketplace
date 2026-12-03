---
description: "Design multi-tenant tenant_id isolation across JWT claims, Entra tid allowlists, OPA/Cedar policies, and database RLS"
---

# `/auth-zerotrust:multitenant` - Multi-Tenant Isolation & `tid` Pinning

Bind authenticated `tenant_id` / Entra `tid` claims end-to-end through API authorization policies (`OPA` / `Cedar` / `OpenFGA`) and PostgreSQL Row-Level Security (`RLS`).
