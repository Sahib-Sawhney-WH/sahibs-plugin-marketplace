---
description: "Audit .graphql/.gql SDL schemas and Python/TS/C#/Go resolvers for N+1 storms, singleton DataLoader leaks, Float money fields, and leaky ACL names"
argument-hint: "[target-dir-or-file]"
---

# `/graphql-bridge:audit` - Static GraphQL Schema & Resolver Audit

Execute this procedural checklist to audit GraphQL SDL schemas and BFF/subgraph resolvers across Python, TypeScript, .NET, and Go:

1. [ ] **Load Rule Catalog**: Read `${CLAUDE_PLUGIN_ROOT}/skills/graphql-review-and-validate/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/graphql-bridge-shared/references/version-matrix-and-forbidden-patterns.md`.
2. [ ] **Run Static Analyzer**:
   - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/graphql-review-and-validate/scripts/validate_graphql_bff.py" ${ARGUMENTS:-.} --json`.
3. [ ] **Triage `CRITICAL` Findings First**:
   - `GQL-NPLUS1-001`: Replace direct `fetch`, `axios`, `httpx`, `http.Get`, or `DaprClient` calls inside nested entity resolvers with request-scoped `DataLoader`s.
   - `GQL-CACHE-001`: Move module/package-global `DataLoader` or `dataloadgen.NewLoader` instances into per-request `context` / middleware (`max_batch_size=100`).
   - `GQL-SEC-001`: Add `QueryDepthLimiter(8)` / `depthLimit(8)` / `maxDepth` / `AddMaxExecutionDepthRule(8)` / `FixedComplexityLimit(1000)` and guard `introspection` by `NODE_ENV`.
   - `GQL-SCHEMA-003` & `GQL-FED-001`: Make `@oneOf` fields nullable without defaults, and ensure all `@key` fields exist on the `type`.
4. [ ] **Remediate `WARNING` Contract & Cache Findings**:
   - Fix `Float` money fields (`GQL-SCHEMA-001`), unbounded entity lists (`GQL-SCHEMA-002`), leaky snake_case fields (`GQL-ACL-001`), `connect/v0.4` `$."@odata..."` syntax (`GQL-FED-002`), and `Vary: Accept-Language` (`GQL-I18N-001`).
5. [ ] **Re-Verify Clean Pass**: Re-run `validate_graphql_bff.py` and confirm `PASSED` with zero findings.
