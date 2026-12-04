---
description: "Audit Kubernetes and CNCF platform manifests for retired apiVersions, PDB deadlocks, HPA+KEDA conflicts, missing ReferenceGrants, Kyverno deprecations, and PSS gaps"
---

# `/k8s-platform:audit` - Multi-CRD Platform Audit Checklist

Follow this procedural checklist using `${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/SKILL.md`:

- [ ] **1. Render Overlays / Charts (If Applicable)**: If the target contains Kustomize overlays (`kustomization.yaml`) or Helm charts (`Chart.yaml`), render YAML via `kubectl kustomize` or `helm template` into a scratch file for full fidelity.
- [ ] **2. Run Multi-CRD Validator**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" ${ARGUMENTS:-.} --json
  ```
- [ ] **3. Triage `CRITICAL` Blockers First**:
  - `KPLAT-API-001`: Upgrade retired `apiVersion`s (`v1alpha5` `Provisioner`, `v1beta1` `Ingress`, `v1alpha1` ESO, `ReferencePolicy`).
  - `KPLAT-SEC-001`: Enforce Restricted PSS (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, pinned tags) across all container types.
  - `KPLAT-PDB-001` / `KPLAT-KEDA-001` / `KPLAT-GW-001`: Unblock node drains, remove duplicate HPAs, and add missing `ReferenceGrant`s (`gateway.networking.k8s.io/v1`).
- [ ] **4. Triage Operational & Deprecation `WARNING`s**:
  - `K8S-POL-001`: Migrate legacy `kyverno.io/v1` `ClusterPolicy` to `policies.kyverno.io/v1` `ValidatingPolicy` or `admissionregistration.k8s.io/v1` `ValidatingAdmissionPolicy`.
  - `KPLAT-ADM-001` / `KPLAT-ARGO-001` / `KPLAT-ESO-001`: Add `kube-system` exclusions, `ServerSideApply=true`, and ESO rotation intervals.
- [ ] **5. Re-Verify Clean Pass**: Re-run `validate_k8s_platform.py` after edits to confirm exit code `0`.
