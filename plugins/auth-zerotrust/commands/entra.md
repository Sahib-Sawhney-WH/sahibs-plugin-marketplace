---
description: "Configure Microsoft Entra ID v2.0 API protection, scp vs roles checks, and cached On-Behalf-Of (OBO) microservice propagation"
---

# `/auth-zerotrust:entra` - Entra ID v2.0 & On-Behalf-Of (`OBO`)

Implement Microsoft Entra ID v2.0 API protection and cached On-Behalf-Of (`OBO`) propagation in `$ARGUMENTS` using `${CLAUDE_PLUGIN_ROOT}/skills/auth-entra-id-and-obo/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/auth-entra-id-and-obo/references/obo-passkeys-and-postgres-rls-blueprints.md`:

## Implementation Checklist

- [ ] **1. Set Microsoft Graph App Manifest `api.requestedAccessTokenVersion: 2`**:
  - Configure `"api": { "requestedAccessTokenVersion": 2 }` in the Microsoft Graph app manifest (replacing the retired Azure AD Graph property `accessTokenAcceptedVersion: 2`) so Entra issues v2.0 tokens (`iss = https://login.microsoftonline.com/{tid}/v2.0`).
- [ ] **2. Enforce Audience, Tenant `tid` & Permission Claims**:
  - Validate JWKS signature, exact `aud` (`api://<app-id>`, never Microsoft Graph `00000003-0000-0000-c000-000000000000`), `iss`, `exp`, and `tid` allowlist, then require delegated `scp` or app-only `roles` on every route.
- [ ] **3. Configure Singleton Distributed-Cache OBO Client (`AUTH-ENTRA-001`)**:
  - Reuse a singleton `msal.ConfidentialClientApplication` (`acquire_token_on_behalf_of`) or `.NET` `AddMicrosoftIdentityWebApi` + `EnableTokenAcquisitionToCallDownstreamApi` + `AddDistributedTokenCaches` backed by Redis/SQL partitioned by user assertion hash.
- [ ] **4. Replace Client Secrets with Workload Identity Assertions**:
  - Authenticate the confidential OBO app using a Federated Identity Credential (`client_assertion` from Azure Managed Identity or Kubernetes projected ServiceAccount token).
- [ ] **5. Propagate CAE Claims Challenges & Validate**:
  - Surface downstream `WWW-Authenticate` `claims` challenges (`MsalUiRequiredException` / `cp1`) to callers, and run `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-review-and-validate/scripts/validate_auth.py" .`.
