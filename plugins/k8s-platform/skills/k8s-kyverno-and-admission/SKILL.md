---
name: k8s-kyverno-and-admission
description: "Author native Kubernetes CEL ValidatingAdmissionPolicy and Kyverno policies.kyverno.io/v1 (ValidatingPolicy, ImageValidatingPolicy) rules with kube-system exclusions."
---

# Native Kubernetes CEL & Kyverno `policies.kyverno.io/v1` Admission Policies

Enforce admission and supply-chain guardrails at the Kubernetes API server without webhook deadlocks or deprecated CRDs.

> **Kyverno `1.17` -> `1.20` Migration (`K8S-POL-001`)**: Kyverno `1.17` deprecated legacy JMESPath `kyverno.io/v1` `ClusterPolicy`, `Policy`, and `CleanupPolicy` (removed in Kyverno `1.20`), replacing them with CEL-based **`policies.kyverno.io/v1`** (`ValidatingPolicy`, `MutatingPolicy`, `GeneratingPolicy`, `ImageValidatingPolicy`, `DeletingPolicy`) alongside native Kubernetes **`admissionregistration.k8s.io/v1` `ValidatingAdmissionPolicy`**.

## References
- **Version matrix & `K8S-POL-001`**: [version-matrix-and-forbidden-apis.md](../k8s-platform-shared/references/version-matrix-and-forbidden-apis.md)
- **Cosign signing & `kyverno test` offline CI**: [mesh-probes-quotas-signing-and-testing.md](../k8s-gateway-api-and-mesh/references/mesh-probes-quotas-signing-and-testing.md)

---

## 1. Native Kubernetes `ValidatingAdmissionPolicy` (`admissionregistration.k8s.io/v1`, K8s `1.30+` GA)

Runs in-process inside `kube-apiserver` with zero webhook latency or SPOF risk:

```yaml
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: require-non-root-and-pinned-tag
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
  validations:
    - expression: "object.spec.containers.all(c, !c.image.endsWith(':latest') && (c.image.contains(':') || c.image.contains('@sha256:')))"
      message: "All container images must use an explicit version tag or @sha256 digest."
---
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata:
  name: require-non-root-and-pinned-tag-binding
spec:
  policyName: require-non-root-and-pinned-tag
  validationActions: [Deny]
  matchResources:
    namespaceSelector:
      matchExpressions:
        - key: kubernetes.io/metadata.name
          operator: NotIn
          values: ["kube-system", "kyverno"]
```

---

## 2. Kyverno CEL `ValidatingPolicy` & Cosign `ImageValidatingPolicy` (`policies.kyverno.io/v1`)

Always exclude `kube-system` and `kyverno` when `failurePolicy: Fail` is set (`KPLAT-ADM-001`):

```yaml
apiVersion: policies.kyverno.io/v1
kind: ValidatingPolicy
metadata:
  name: disallow-privilege-escalation
spec:
  failurePolicy: Fail
  validationActions: [Deny]
  matchConstraints:
    namespaceSelector:
      matchExpressions:
        - key: kubernetes.io/metadata.name
          operator: NotIn
          values: ["kube-system", "kyverno"]
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
  validations:
    - expression: "object.spec.containers.all(c, has(c.securityContext) && c.securityContext.allowPrivilegeEscalation == false)"
      message: "Containers must set securityContext.allowPrivilegeEscalation: false."
---
apiVersion: policies.kyverno.io/v1
kind: ImageValidatingPolicy
metadata:
  name: verify-cosign-sigstore
spec:
  failurePolicy: Fail
  validationActions: [Deny]
  matchConstraints:
    namespaceSelector:
      matchExpressions:
        - key: kubernetes.io/metadata.name
          operator: NotIn
          values: ["kube-system", "kyverno"]
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
  matchImageReferences:
    - glob: "ghcr.io/acme/*"
  attestors:
    - name: sigstore-oidc
      cosign:
        keyless:
          identities:
            - issuer: "https://token.actions.githubusercontent.com"
              subjectRegExp: "^https://github\\.com/acme/.*$"
          rekor:
            url: "https://rekor.sigstore.dev"
  validations:
    - expression: "images.containers.map(img, verifyImageSignatures(img, [attestors.sigstore_oidc])).all(v, v > 0)"
      message: "Images from ghcr.io/acme/* must carry a verified Cosign Sigstore signature."
```
