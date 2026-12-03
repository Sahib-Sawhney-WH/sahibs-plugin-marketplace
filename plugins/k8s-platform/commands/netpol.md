---
description: "Configure default-deny Kubernetes NetworkPolicies with explicit DNS (UDP/TCP 53) and namespace/pod egress allowlists"
---

# `/k8s-platform:netpol` - Zero-Trust Kubernetes `NetworkPolicy`

Scaffold default-deny ingress/egress `NetworkPolicy` manifests paired with explicit `kube-dns`/`CoreDNS` port `53` egress and least-privilege service-to-service rules using `skills/k8s-pod-security-and-pdb/SKILL.md`.
