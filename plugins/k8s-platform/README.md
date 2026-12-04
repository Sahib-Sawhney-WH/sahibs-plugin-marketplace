# K8s Platform - Gateway API, Argo CD, KEDA, External Secrets & Kyverno Plugin (`v1.1.0`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**Cloud-Native Kubernetes Platform Engineering** plugin for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, and GitHub Copilot**.

Covers **Gateway API (`v1.5` `ReferenceGrant` `v1` + GAMMA East-West Service Mesh + safe `Ingress` converter CLI)**, **Argo CD GitOps**, **KEDA event autoscaling**, **Karpenter `v1`**, **External Secrets Operator `v1`**, **Cert-Manager `v1`**, **Restricted Pod Security Standards, Probes, `ResourceQuota`/RBAC**, **drain-safe `PodDisruptionBudget`s**, and **Native CEL `ValidatingAdmissionPolicy` + Kyverno `policies.kyverno.io/v1` (`ValidatingPolicy`, `ImageValidatingPolicy`)** - backed by live multi-CRD `PostToolUse` guardrails.

---

## Installation

```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install k8s-platform@sahibs-plugin-marketplace

# Or via Universal Skills CLI
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/k8s-platform
```

---

## What's Inside (`v1.1.0`)

- **8 Modular Skills**: `k8s-gateway-api-and-mesh`, `k8s-argocd-gitops`, `k8s-keda-and-karpenter`, `k8s-external-secrets-and-certs`, `k8s-pod-security-and-pdb`, `k8s-kyverno-and-admission`, `k8s-platform-review-and-validate`, and `k8s-platform-shared` (with Kubernetes `1.30`-`1.34+` version matrix, GAMMA mesh, probes/quotas, Cosign image signing, and `kubeconform`/`kyverno test`/`kind` guides).
- **10 Procedural Slash Commands**: `/k8s-platform:gateway`, `/k8s-platform:argocd`, `/k8s-platform:keda`, `/k8s-platform:karpenter`, `/k8s-platform:secrets`, `/k8s-platform:harden`, `/k8s-platform:policy`, `/k8s-platform:audit`, `/k8s-platform:drain-check`, `/k8s-platform:netpol`.
- **5 Specialized Subagents**: `gateway-api-architect`, `gitops-argocd-engineer`, `autoscaling-specialist`, `k8s-security-auditor`, `admission-policy-author`.
- **Zero-Loss Ingress Migration & Live Guardrails**: `migrate_ingress_to_gateway.py` translates safe rewrites/redirects/timeouts while surfacing explicit `MIGRATION-WARNING` diagnostics for `auth-url`, mTLS, IP allowlists, snippets, regex paths, and named Service ports; `validate_k8s_platform.py` + `post-edit-guardrail.mjs` enforce `KPLAT-*` and `K8S-POL-001` in real time.
