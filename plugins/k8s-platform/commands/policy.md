---
description: "Author Kyverno ClusterPolicy and native Kubernetes CEL ValidatingAdmissionPolicy guardrails with safe kube-system exclusions"
---

# `/k8s-platform:policy` - Kyverno & Native CEL Admission Policies

Generate `ValidatingAdmissionPolicy` (CEL) or Kyverno `ClusterPolicy` rules using `skills/k8s-kyverno-and-admission/SKILL.md`, ensuring `kube-system` is excluded on `failurePolicy: Fail` policies (`KPLAT-ADM-001`).
