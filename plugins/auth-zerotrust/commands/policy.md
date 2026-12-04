---
description: "Author fail-closed OPA Rego v1 (default allow := false) or Cedar (permit/forbid) authorization policies"
---

# `/auth-zerotrust:policy` - Policy-as-Code (`OPA Rego v1` & `Cedar`)

Author and verify deterministic, fail-closed authorization policies in `$ARGUMENTS` using `${CLAUDE_PLUGIN_ROOT}/skills/auth-abac-opa-and-cedar/SKILL.md`:

## Policy Authoring Checklist

- [ ] **1. Define Verified Policy Input Contract**:
  - Populate `subject`/`principal` (`id`, `tenant_id`, `roles`, `scopes`, `mfa`, `suspended`), `action`, and `resource` (`id`, `tenant_id`, `owner_id`, `legal_hold`) strictly from verified token/database state.
- [ ] **2. Enforce Explicit Fail-Closed Defaults (`AUTH-POL-001`)**:
  - In OPA `.rego`, declare `default allow := false` at package top level (include `import rego.v1` when supporting OPA `0.59-0.70` alongside OPA `1.0+`).
  - In `.cedar`, constrain every `permit` statement by explicit principal/action/resource scope or `when` condition; never write `permit(principal, action, resource);` or `when { true }`.
- [ ] **3. Layer Tenant Isolation & Guardrail `forbid` Rules**:
  - Require tenant equality on resource access and enforce explicit `forbid` / negative conditions for suspended accounts, unverified step-up MFA on sensitive actions, and legal holds.
- [ ] **4. Author Positive & Negative Policy Unit Tests**:
  - Add `*_test.rego` or Cedar test suites asserting allow on valid tenant+scope, deny on cross-tenant access, deny on missing scope, and deny when a `forbid` condition triggers.
- [ ] **5. Run Static Policy Verifier**:
  - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-abac-opa-and-cedar/scripts/check_authz_model.py" .` and confirm `Status: PASSED`.
