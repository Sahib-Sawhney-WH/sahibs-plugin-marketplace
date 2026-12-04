---
name: k8s-platform-review-and-validate
description: "Validate Kubernetes workloads, Gateway API v1.5 routes, Argo CD apps, KEDA/Karpenter autoscalers, External Secrets, PDBs, and CEL/Kyverno policies via validate_k8s_platform.py."
---

# Kubernetes Platform Multi-CRD Validator & Offline Testing

Run `scripts/validate_k8s_platform.py` across raw YAML, Kustomize overlays, or rendered Helm output to enforce `KPLAT-*` and `K8S-POL-001` invariants.

## References
- **Complete `KPLAT-*` & `K8S-POL-001` rule catalog**: [crd-matrix-and-rule-catalog.md](../k8s-platform-shared/references/crd-matrix-and-rule-catalog.md)
- **Version matrix & retired APIs**: [version-matrix-and-forbidden-apis.md](../k8s-platform-shared/references/version-matrix-and-forbidden-apis.md)
- **Kustomize, Helm, `kubeconform`, `kyverno test` & `kind` testing**: [mesh-probes-quotas-signing-and-testing.md](../k8s-gateway-api-and-mesh/references/mesh-probes-quotas-signing-and-testing.md)

## CLI Usage

```bash
# Audit directory or rendered Kustomize/Helm YAML
python "${CLAUDE_SKILL_DIR}/scripts/validate_k8s_platform.py" <manifests-dir>

# Emit structured JSON report for automation
python "${CLAUDE_SKILL_DIR}/scripts/validate_k8s_platform.py" <manifests-dir> --json
```
