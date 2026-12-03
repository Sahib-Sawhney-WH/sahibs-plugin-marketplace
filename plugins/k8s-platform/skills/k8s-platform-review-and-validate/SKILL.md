---
name: k8s-platform-review-and-validate
description: "Validate Kubernetes workloads, Gateway API routes, Argo CD apps, KEDA/Karpenter autoscalers, External Secrets, PDBs, and admission policies via validate_k8s_platform.py."
---

# Kubernetes Platform Multi-CRD Validator

Run `scripts/validate_k8s_platform.py` across manifests, Kustomize overlays, or rendered Helm output.

## Reference
- **Complete `KPLAT-*` rule catalog**: [crd-matrix-and-rule-catalog.md](../k8s-platform-shared/references/crd-matrix-and-rule-catalog.md)

```bash
python skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py <manifests-dir>
```
