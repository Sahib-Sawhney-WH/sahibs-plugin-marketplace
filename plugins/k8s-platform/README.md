# K8s Platform - Gateway API, Argo CD, KEDA, External Secrets & Kyverno Plugin (`v1.0.1`)

[![Validate Plugins](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml/badge.svg)](https://github.com/Sahib-Sawhney-WH/sahibs-plugin-marketplace/actions/workflows/ci.yml)

**Cloud-Native Kubernetes Platform Engineering** plugin for **Claude Code, Google Antigravity, Cursor, Gemini CLI, OpenAI Codex, and GitHub Copilot**.

Covers **Gateway API (`v1` + `Ingress` converter CLI)**, **Argo CD GitOps**, **KEDA event autoscaling**, **Karpenter `v1`**, **External Secrets Operator**, **Cert-Manager**, **Restricted Pod Security Standards**, **drain-safe `PodDisruptionBudget`s**, and **Kyverno / CEL `ValidatingAdmissionPolicy`** - backed by live multi-CRD `PostToolUse` guardrails.

---

## Installation

```bash
/plugin marketplace add Sahib-Sawhney-WH/sahibs-plugin-marketplace
/plugin install k8s-platform@sahibs-plugin-marketplace

# Or via Universal Skills CLI
npx skills add Sahib-Sawhney-WH/sahibs-plugin-marketplace/plugins/k8s-platform
```

---

## What's Inside (`v1.0.1`)

- **8 Modular Skills**: `k8s-gateway-api-and-mesh`, `k8s-argocd-gitops`, `k8s-keda-and-karpenter`, `k8s-external-secrets-and-certs`, `k8s-pod-security-and-pdb`, `k8s-kyverno-and-admission`, `k8s-platform-review-and-validate`, and `k8s-platform-shared`.
- **10 Slash Commands**: `/k8s-platform:gateway`, `/k8s-platform:argocd`, `/k8s-platform:keda`, `/k8s-platform:karpenter`, `/k8s-platform:secrets`, `/k8s-platform:harden`, `/k8s-platform:policy`, `/k8s-platform:audit`, `/k8s-platform:drain-check`, `/k8s-platform:netpol`.
- **5 Specialized Subagents**: `gateway-api-architect`, `gitops-argocd-engineer`, `autoscaling-specialist`, `k8s-security-auditor`, `admission-policy-author`.
