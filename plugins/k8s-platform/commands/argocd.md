---
description: "Scaffold Argo CD Application and ApplicationSet manifests with deterministic sync waves, ServerSideApply=true, and HPA/KEDA ignoreDifferences"
---

# `/k8s-platform:argocd` - Argo CD GitOps & `ApplicationSet`

Author Argo CD GitOps manifests using `skills/k8s-argocd-gitops/SKILL.md` with `-5 -> -2 -> 0 -> 2` sync waves, `ServerSideApply=true` on CRD repos, and `/spec/replicas` `ignoreDifferences`.
