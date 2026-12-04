---
description: "Audit Kubernetes and CNCF platform manifests for retired apiVersions, PDB deadlocks, HPA+KEDA conflicts, missing ReferenceGrants, and PSS gaps"
---

# `/k8s-platform:audit` - Multi-CRD Platform Audit

Run `python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" .` and remediate all `KPLAT-*` findings.
