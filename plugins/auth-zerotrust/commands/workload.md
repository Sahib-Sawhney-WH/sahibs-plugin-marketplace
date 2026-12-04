---
description: "Replace static internal API keys with Kubernetes projected ServiceAccount TokenRequests, Workload Identity, or SPIFFE SVIDs"
---

# `/auth-zerotrust:workload` - Keyless Service-to-Service Workload Auth

Replace static shared internal API keys and long-lived client secrets in `$ARGUMENTS` using `${CLAUDE_PLUGIN_ROOT}/skills/auth-workload-and-mtls/SKILL.md`:

## Workload Identity Checklist

- [ ] **1. Mount Bounded Kubernetes Projected ServiceAccount Tokens**:
  - Configure `projected.sources[].serviceAccountToken` with a target-specific `audience` (for example `api://billing-internal`) and `600 <= expirationSeconds <= 3600` (such as `expirationSeconds: 600` or `900`; Kubernetes enforces `600` seconds / 10 minutes as the strict minimum, so never specify `< 600` or `<= 600`) and set `automountServiceAccountToken: false` at pod default level.
- [ ] **2. Refresh Projected Tokens Dynamically Before Expiry**:
  - Re-read the projected token file from disk before cached expiration (kubelet rotates projected tokens automatically at ~80% lifetime) rather than reading once at process startup.
- [ ] **3. Configure Cloud Workload Identity Federation (`OIDC -> Cloud IAM`)**:
  - Exchange projected ServiceAccount tokens via Azure Entra Federated Identity Credentials (`azure.workload.identity/use: "true"`), AWS EKS Pod Identity / IRSA, or GCP Workload Identity Federation instead of storing cloud client secrets.
- [ ] **4. Enforce Strict Peer `aud` + `sub` / SPIFFE ID Verification**:
  - On receiving microservices, verify JWKS/TokenReview signature, exact `aud`, and caller `sub` allowlist (`system:serviceaccount:<ns>:<sa>`) or SPIFFE mTLS `spiffe://<trust-domain>/ns/<ns>/sa/<sa>` X.509/JWT-SVIDs.
- [ ] **5. Audit for Residual Static Secrets**:
  - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-review-and-validate/scripts/validate_auth.py" .` to confirm zero hardcoded signing or client secrets remain.
