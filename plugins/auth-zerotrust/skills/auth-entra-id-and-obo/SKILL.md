---
name: auth-entra-id-and-obo
description: "Configure Microsoft Entra ID v2.0 API authentication, App Roles vs Delegated Scopes, On-Behalf-Of (OBO) microservice propagation with distributed MSAL caching, and multi-tenant tid validation."
---

# Microsoft Entra ID v2.0 & On-Behalf-Of (`OBO`) Propagation

Propagate delegated user identity across microservice hops without token-passthrough confused-deputy bugs or Entra `429` throttling.

## Reference
- **Entra v2.0 vs v1.0 claims & `AUTH-ENTRA-001`**: [claims-and-rule-catalog.md](../auth-zerotrust-shared/references/claims-and-rule-catalog.md)

---

## Core Entra ID Rules

1. **Set `"accessTokenAcceptedVersion": 2` on the API App Registration**:
   - Ensures Entra issues v2.0 tokens (`https://login.microsoftonline.com/{tid}/v2.0`) matching your v2.0 OIDC discovery metadata.
2. **Singleton `ConfidentialClientApplication` + Distributed Cache (`AUTH-ENTRA-001`)**:
   - Never call `msal.ConfidentialClientApplication(...)` inside a FastAPI/Flask route handler - instantiating a fresh in-memory cache per request forces a network round-trip to Entra on every API call and triggers rate-limit throttling.
   - In `.NET`, register `builder.Services.AddMicrosoftIdentityWebApi(builder.Configuration).EnableTokenAcquisitionToCallDownstreamApi().AddDistributedTokenCaches();` backed by Redis/Postgres.
3. **Workload Identity Client Assertions Over Client Secrets**:
   - Authenticate confidential OBO apps in AKS/ACA/EKS/GKE using a Federated Identity Credential (`client_assertion` from Managed Identity / Kubernetes projected token) rather than rotating 24-month client secrets.
