---
name: k8s-kyverno-and-admission
description: "Author Kyverno ClusterPolicy and native Kubernetes CEL ValidatingAdmissionPolicy rules with safe kube-system exclusions to prevent cluster-recovery deadlocks."
---

# Kyverno & Native CEL `ValidatingAdmissionPolicy`

Enforce organizational guardrails at the Kubernetes API server without creating webhook single points of failure.

---

## Critical Admission Safety Rule (`KPLAT-ADM-001`)

1. **Prefer Native CEL `ValidatingAdmissionPolicy` (`admissionregistration.k8s.io/v1`, K8s `1.30+` GA)** for pure schema/field checks: runs in-process inside `kube-apiserver` with zero network webhook latency or SPOF risk!
2. **Exclude Control-Plane Namespaces on Webhook Policies**: Whenever a Kyverno `ClusterPolicy` or `ValidatingWebhookConfiguration` sets `failurePolicy: Fail`, always exclude `kube-system`, `kyverno`, and CNI/CSI namespaces so CNI/CoreDNS pods can still reschedule if the admission webhook pods are down.
