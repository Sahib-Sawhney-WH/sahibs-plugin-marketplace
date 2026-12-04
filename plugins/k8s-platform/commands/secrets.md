---
description: "Wire External Secrets Operator v1 (ExternalSecret & ClusterSecretStore) with Workload Identity and Cert-Manager v1 Gateway TLS rotation"
---

# `/k8s-platform:secrets` - External Secrets `v1` & Cert-Manager `v1` Checklist

Follow this procedural checklist using `${CLAUDE_PLUGIN_ROOT}/skills/k8s-external-secrets-and-certs/SKILL.md`:

- [ ] **1. Eliminate Raw Git Secrets**:
  - Scan `$ARGUMENTS` for plaintext or base64-encoded `kind: Secret` manifests and replace them with `external-secrets.io/v1` `ExternalSecret` resources (`v1beta1` was removed in ESO `v0.17+`).
- [ ] **2. Configure Keyless `ClusterSecretStore` / `SecretStore`**:
  - Authenticate to AWS Secrets Manager, Azure Key Vault, GCP Secret Manager, or HashiCorp Vault via Workload Identity / IRSA / Kubernetes ServiceAccount tokens (never static cloud API keys).
- [ ] **3. Author Rotation-Ready `ExternalSecret` (`KPLAT-ESO-001`)**:
  - Set `spec.secretStoreRef.name` and `kind`, `spec.refreshInterval: 1h` (never `"0"` unless `refreshPolicy: CreatedOnce` is intentional), and `target.creationPolicy: Owner`.
- [ ] **4. Automate Gateway TLS with `cert-manager.io/v1`**:
  - Scaffold `ClusterIssuer` (`gatewayHTTPRoute` HTTP-01 or DNS-01 solver) and `Certificate` (`privateKey.algorithm: ECDSA`, `rotationPolicy: Always`, `renewBefore: 720h`).
  - Add a `gateway.networking.k8s.io/v1` `ReferenceGrant` if the `Certificate` `Secret` lives in a different namespace than the `Gateway`.
- [ ] **5. Validate Manifests**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" ${ARGUMENTS:-.}
  ```
