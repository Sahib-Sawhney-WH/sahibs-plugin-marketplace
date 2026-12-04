---
name: k8s-platform-shared
description: "Shared CNCF Kubernetes CRD apiVersion matrix (Gateway API v1.5, Argo CD, KEDA, Karpenter v1, External Secrets v1, Cert-Manager, Kyverno 1.17-1.20) and rule catalog."
disable-model-invocation: true
user-invocable: false
---

# Shared K8s Platform Reference Library

Internal reference assets for sibling `k8s-platform` skills (`../k8s-platform-shared/...`):

- [crd-matrix-and-rule-catalog.md](./references/crd-matrix-and-rule-catalog.md) - Current GA/stable `apiVersion` matrix vs retired alpha/beta CRDs plus `KPLAT-*` and `K8S-POL-001` validator rule codes.
- [version-matrix-and-forbidden-apis.md](./references/version-matrix-and-forbidden-apis.md) - Kubernetes `1.30` - `1.34+`, Gateway API `v1.5`, Kyverno `1.17` - `1.20`, Karpenter `v1`, ESO `v0.17+`, Argo CD, and KEDA feature floors plus forbidden CRDs.
