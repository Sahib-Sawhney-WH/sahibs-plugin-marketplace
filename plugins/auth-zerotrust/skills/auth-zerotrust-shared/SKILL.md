---
name: auth-zerotrust-shared
description: "Shared OAuth 2.1, RFC 9700, DPoP, Multi-IdP claim comparison tables, Entra OBO/Passkey/Postgres-RLS blueprints, and AUTH-* validator rule catalog."
disable-model-invocation: true
user-invocable: false
---

# Shared Auth Zero-Trust Reference Library

Internal reference assets shared across all `auth-zerotrust` skills:

- [claims-and-rule-catalog.md](./references/claims-and-rule-catalog.md) - Microsoft Entra ID v2.0 (`api.requestedAccessTokenVersion: 2`) vs v1.0 claim table and the complete `AUTH-*` static validator rule catalog.
- [version-matrix-idp-comparison-and-forbidden-patterns.md](./references/version-matrix-idp-comparison-and-forbidden-patterns.md) - OAuth 2.1 / RFC 9700 / RFC 9449 (`DPoP`) baseline matrix, Entra ID v2.0 vs Auth0 vs Okta vs Keycloak vs AWS Cognito comparison table, refresh-token rotation + reuse family revocation, and the 14 Forbidden Auth Anti-Patterns.
- [obo-passkeys-and-postgres-rls-blueprints.md](../auth-entra-id-and-obo/references/obo-passkeys-and-postgres-rls-blueprints.md) - Working Python MSAL & .NET `Microsoft.Identity.Web` OBO implementations, TypeScript WebAuthn/Passkey ceremonies with `signCount` clone detection, and PostgreSQL `FORCE ROW LEVEL SECURITY` + `SET LOCAL` tenant isolation blueprints.
