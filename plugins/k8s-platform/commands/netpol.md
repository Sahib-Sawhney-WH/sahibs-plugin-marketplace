---
description: "Configure zero-trust default-deny Kubernetes NetworkPolicies with explicit CoreDNS (UDP/TCP 53) and least-privilege ingress/egress allowlists"
---

# `/k8s-platform:netpol` - Zero-Trust Kubernetes `NetworkPolicy` Checklist

Follow this procedural checklist using `${CLAUDE_PLUGIN_ROOT}/skills/k8s-pod-security-and-pdb/SKILL.md`:

- [ ] **1. Map Namespace Traffic Flows**:
  - Inventory pod labels (`app.kubernetes.io/name`), upstream ingress callers (Gateway controller namespace or GAMMA waypoint/sidecar), and downstream egress targets (peer services, databases, cloud APIs).
- [ ] **2. Author Namespace Default-Deny Baseline**:
  - Create a `networking.k8s.io/v1` `NetworkPolicy` with `podSelector: {}` and `policyTypes: [Ingress, Egress]` so unapproved lateral movement is blocked by default.
- [ ] **3. Preserve CoreDNS Resolution (`UDP/TCP 53`)**:
  - Explicitly permit egress to `namespaceSelector.matchLabels["kubernetes.io/metadata.name"]: kube-system` on both `UDP 53` and `TCP 53` so DNS lookups never break.
- [ ] **4. Add Explicit Ingress & Egress Rules**:
  - Restrict ingress `from` specific `namespaceSelector` + `podSelector` pairs on exact container ports (`targetPort`), not wide port ranges.
  - Restrict external CIDR `ipBlock` egress to required ports (such as `TCP 443` or `TCP 5432`) while excluding cloud instance metadata (`169.254.169.254/32`) where appropriate.
- [ ] **5. Validate Manifests**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" ${ARGUMENTS:-.}
  ```
