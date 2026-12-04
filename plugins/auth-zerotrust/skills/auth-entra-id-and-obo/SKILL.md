---
name: auth-entra-id-and-obo
description: "Configure Microsoft Entra ID v2.0 API authentication (api.requestedAccessTokenVersion: 2), App Roles vs Scopes, cached On-Behalf-Of (OBO), and multi-tenant tid isolation."
---

# Microsoft Entra ID v2.0 & On-Behalf-Of (`OBO`) Propagation

Propagate delegated user identity across microservice hops without token-passthrough confused-deputy bugs, Entra `429` throttling, or cross-tenant leaks.

## References
- **Working Python MSAL OBO, .NET `ITokenAcquisition` OBO & PostgreSQL RLS blueprints**: [obo-passkeys-and-postgres-rls-blueprints.md](./references/obo-passkeys-and-postgres-rls-blueprints.md)
- **Entra v2.0 vs v1.0 claims & `AUTH-ENTRA-001` catalog**: [claims-and-rule-catalog.md](../auth-zerotrust-shared/references/claims-and-rule-catalog.md)
- **Entra vs Auth0/Okta/Keycloak/Cognito comparison matrix**: [version-matrix-idp-comparison-and-forbidden-patterns.md](../auth-zerotrust-shared/references/version-matrix-idp-comparison-and-forbidden-patterns.md)

---

## Core Entra ID v2.0 & OBO Invariants

1. **Set `api.requestedAccessTokenVersion: 2` in the Microsoft Graph App Manifest**:
   - Microsoft Graph's application manifest uses `"api": { "requestedAccessTokenVersion": 2 }` (`accessTokenAcceptedVersion: 2` was the retired legacy Azure AD Graph manifest property).
   - Ensures Entra issues v2.0 tokens (`iss = https://login.microsoftonline.com/{tid}/v2.0`) carrying `scp`, `roles`, and `azp`.
   - **Never validate Microsoft Graph access tokens** (`aud = 00000003-0000-0000-c000-000000000000`) inside your own API; expose custom scopes (`api://<app-id>/Orders.ReadWrite`) and App Roles.
2. **Enforce `scp` / `roles` + Multi-Tenant `tid` Allowlists**:
   - Check signature, `aud`, `iss`, and `exp`, then require either a delegated scope (`scp`) or an app-only role (`roles`) on every protected endpoint.
   - For multi-tenant authorities (`/organizations` or `/common`), verify `tid` against an explicit onboarded tenant allowlist before trusting `https://login.microsoftonline.com/{tid}/v2.0` or setting `SET LOCAL app.current_tenant_id` in PostgreSQL RLS.
3. **Singleton `ConfidentialClientApplication` + User-Partitioned Distributed Cache (`AUTH-ENTRA-001`)**:
   - Never call `msal.ConfidentialClientApplication(...)` inside a FastAPI/Flask route handler; creating a fresh client per request discards MSAL metadata/HTTP pooling and triggers Entra `429` rate limits.
   - Reuse a singleton client with a Redis/SQL `SerializableTokenCache` partitioned by `SHA-256` of the inbound user assertion, or `.NET` `AddMicrosoftIdentityWebApi` + `EnableTokenAcquisitionToCallDownstreamApi` + `AddDistributedTokenCaches`.
4. **Workload Identity Assertions & CAE Claims Challenges**:
   - Authenticate confidential OBO apps using Federated Identity Credentials (`client_assertion` from Azure Managed Identity or Kubernetes projected tokens) instead of rotating client secrets, and propagate `WWW-Authenticate` `claims` challenges (`cp1`) when downstream APIs trigger Continuous Access Evaluation.
