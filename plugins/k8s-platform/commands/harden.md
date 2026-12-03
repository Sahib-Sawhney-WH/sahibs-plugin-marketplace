---
description: "Harden Kubernetes Deployments/StatefulSets to Restricted Pod Security Standards, NetworkPolicies, and drain-safe PodDisruptionBudgets"
---

# `/k8s-platform:harden` - Restricted Pod Security & Drain-Safe PDBs

Apply `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities.drop: ["ALL"]`, `RuntimeDefault` seccomp, default-deny `NetworkPolicy`, and `maxUnavailable: 1` `PodDisruptionBudget` manifests using `skills/k8s-pod-security-and-pdb/SKILL.md`.
