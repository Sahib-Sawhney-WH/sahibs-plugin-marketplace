---
description: "Diagnose stuck kubectl drain, Karpenter node consolidation, or rolling upgrade stalls caused by PodDisruptionBudgets or webhooks"
---

# `/k8s-platform:drain-check` - Node Drain & Eviction Deadlock Check

Scan `PodDisruptionBudget` (`KPLAT-PDB-001`), single-replica stateful workloads, and `failurePolicy: Fail` webhooks (`KPLAT-ADM-001`) via `validate_k8s_platform.py` to unblock cluster upgrades.
