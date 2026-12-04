---
description: "Design multi-tenant tenant_id isolation across JWT claims, Entra tid allowlists, OPA/Cedar policies, and database RLS"
---

# `/auth-zerotrust:multitenant` - Multi-Tenant Isolation & PostgreSQL RLS

Implement defense-in-depth multi-tenant isolation across `$ARGUMENTS` using `${CLAUDE_PLUGIN_ROOT}/skills/auth-entra-id-and-obo/references/obo-passkeys-and-postgres-rls-blueprints.md` and `${CLAUDE_PLUGIN_ROOT}/skills/auth-zerotrust-shared/references/version-matrix-idp-comparison-and-forbidden-patterns.md`:

## Multi-Tenant Checklist

- [ ] **1. Bind Tenant Context Exclusively from Verified Identity Claims**:
  - Extract canonical tenant ID from verified JWT claims (`tid` in Entra ID, `org_id` in Auth0, realm/org claim in Keycloak/Okta/Cognito); never trust client-supplied `X-Tenant-ID` headers or request body `tenant_id` without proving membership against the verified token.
- [ ] **2. Enforce Multi-Tenant Issuer & `tid` Allowlists**:
  - When accepting multi-tenant authorities (`/organizations` or `/common`), validate `tid` against an onboarded tenant registry before matching per-tenant `iss` (`https://login.microsoftonline.com/{tid}/v2.0`).
- [ ] **3. Scope Fine-Grained Authorization Policies (`OPA` / `Cedar` / `OpenFGA`)**:
  - Enforce `input.subject.tenant_id == input.resource.tenant_id` in Rego (`default allow := false`), `principal.tenantId == resource.tenantId` in Cedar, or `organization` parent tuples in OpenFGA.
- [ ] **4. Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` + `SET LOCAL`**:
  - Run `ALTER TABLE <tbl> ENABLE ROW LEVEL SECURITY; ALTER TABLE <tbl> FORCE ROW LEVEL SECURITY;` with a non-`BYPASSRLS` app role and `USING` + `WITH CHECK` policies reading `NULLIF(current_setting('app.current_tenant_id', true), '')::uuid`.
  - Set tenant context inside every DB transaction via `SELECT set_config('app.current_tenant_id', $1, true)` (`SET LOCAL`, never session-scoped `SET` on pooled connections).
- [ ] **5. Verify Policies & Cross-Tenant Isolation Tests**:
  - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-review-and-validate/scripts/validate_auth.py" .` and add integration tests proving Tenant A credentials read/write zero rows belonging to Tenant B.
