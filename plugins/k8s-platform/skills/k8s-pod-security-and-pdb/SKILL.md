---
name: k8s-pod-security-and-pdb
description: "Harden Kubernetes workloads to Restricted Pod Security Standards, configure zone TopologySpreadConstraints, default-deny NetworkPolicies, and drain-safe PodDisruptionBudgets."
---

# Restricted Pod Security, Network Policies & Drain-Safe PDBs

Harden workloads to pass Kubernetes `pod-security.kubernetes.io/enforce: restricted` without breaking rolling upgrades or node drains.

---

## 1. Restricted Container `securityContext` (`KPLAT-SEC-001`)

```yaml
securityContext:
  runAsNonRoot: true
  runAsUser: 65532
  seccompProfile:
    type: RuntimeDefault
containers:
  - name: app
    image: ghcr.io/acme/orders-api:v1.4.2
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities:
        drop: ["ALL"]
```

## 2. Drain-Safe `PodDisruptionBudget` (`KPLAT-PDB-001`)

- **Never** set `maxUnavailable: 0` / `"0%"` or `minAvailable: "100%"` (or `minAvailable: 1` when `replicas: 1`). Kubernetes eviction API refuses to evict the pod, stalling `kubectl drain`, managed node upgrades, and Karpenter consolidation forever.
- Prefer `maxUnavailable: 1` (or `maxUnavailable: "25%"`) with `replicas >= 2`.
