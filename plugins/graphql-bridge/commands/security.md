---
description: "Harden GraphQL gateways with query depth, complexity, alias, and token limits, persisted operations, introspection lock, and field-level AuthZ"
argument-hint: "[gateway-or-bff-dir]"
---

# `/graphql-bridge:security` - GraphQL DoS & Field-Level AuthZ Hardening

Execute this procedural checklist to apply all 7 GraphQL defense layers before production deployment:

1. [ ] **Load Security Playbook**: Read `${CLAUDE_PLUGIN_ROOT}/skills/graphql-security-and-governance/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/graphql-bridge-shared/references/version-matrix-and-forbidden-patterns.md`.
2. [ ] **Enforce Query Depth, Alias & Cost Caps (`GQL-SEC-001`)**:
   - Configure `QueryDepthLimiter(8)` + `MaxAliasesLimiter(15)` + `MaxTokensLimiter(1000)` (Strawberry), `depthLimit(8)` / `useDepthLimit({ maxDepth: 8 })` (Apollo/Yoga), `.AddMaxExecutionDepthRule(8)` + `.ModifyCostOptions(...)` (HotChocolate 16), or `FixedComplexityLimit(1000)` (`gqlgen`).
3. [ ] **Lock Down Production Introspection (`GQL-SEC-001`)**:
   - Gate introspection via `process.env.NODE_ENV !== "production"` (never hardcode `introspection: true` in production) and publish schemas to your registry in CI.
4. [ ] **Enable Trusted Documents & Field-Level AuthZ**:
   - Allowlist SHA-256 persisted operation hashes for first-party web/mobile apps.
   - Enforce `@authenticated`, `@requiresScopes`, or OpenFGA/OPA policies on sensitive fields (`balance`, `taxId`), plus JWT verification inside `graphql-transport-ws` `onConnect`.
5. [ ] **Ban Binary Multipart Uploads**:
   - Replace `graphql-multipart-request-spec` (`scalar Upload`) with short-lived, size-bounded pre-signed object-storage `PUT` URLs.
6. [ ] **Verify Hardening**: Run `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-review-and-validate/scripts/validate_graphql_bff.py" ${ARGUMENTS:-.}` and confirm zero `GQL-SEC-001` findings.
