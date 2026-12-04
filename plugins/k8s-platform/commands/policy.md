---
description: "Author native Kubernetes CEL ValidatingAdmissionPolicy and Kyverno policies.kyverno.io/v1 (ValidatingPolicy, ImageValidatingPolicy) guardrails"
---

# `/k8s-platform:policy` - Native CEL & Kyverno `policies.kyverno.io/v1` Checklist

Follow this procedural checklist using `${CLAUDE_PLUGIN_ROOT}/skills/k8s-kyverno-and-admission/SKILL.md`:

- [ ] **1. Select the Appropriate CEL Policy Kind**:
  - Pure K8s field/schema validation (`1.30+` GA): `admissionregistration.k8s.io/v1` `ValidatingAdmissionPolicy` + `ValidatingAdmissionPolicyBinding` (in-process inside `kube-apiserver`, zero webhook SPOF).
  - Mutation, resource generation, cleanup, or Cosign image verification (Kyverno `1.17+` / `1.20`): `policies.kyverno.io/v1` `ValidatingPolicy`, `MutatingPolicy`, `GeneratingPolicy`, `ImageValidatingPolicy`, or `DeletingPolicy`.
  - Migrate any legacy `kyverno.io/v1` `ClusterPolicy` / `Policy` / `CleanupPolicy` (`K8S-POL-001`, deprecated in `1.17` and removed in `1.20`).
- [ ] **2. Exclude Control-Plane Namespaces (`KPLAT-ADM-001`)**:
  - On `failurePolicy: Fail` policies, exclude `kube-system`, `kyverno`, and CNI/CSI namespaces via `matchConstraints.namespaceSelector.matchExpressions` (`kubernetes.io/metadata.name` `NotIn` `["kube-system", "kyverno"]`).
- [ ] **3. Enforce Supply-Chain Signing**:
  - Author `policies.kyverno.io/v1` `ImageValidatingPolicy` verifying Cosign keyless Fulcio/Rekor OIDC or KMS attestors.
- [ ] **4. Roll Out Safely**: Start new policies in `Audit` / `Warn` mode before promoting to `Deny`.
- [ ] **5. Validate & Test**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" ${ARGUMENTS:-.}
  ```
