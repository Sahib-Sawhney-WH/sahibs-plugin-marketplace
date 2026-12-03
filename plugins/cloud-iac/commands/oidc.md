---
description: "Configure keyless GitHub Actions or Azure DevOps OIDC Workload Identity Federation to Azure, AWS, or GCP with strict subject pinning"
---

# `/cloud-iac:oidc` - Keyless OIDC CI/CD Federation

Generate federated identity credentials and CI workflows using `skills/iac-iam-and-oidc-cicd/SKILL.md`, separating read-only PR `plan` roles from environment-gated `apply` roles and pinning exact `repo:<org>/<repo>:environment:<env>` subjects (`IAC-OIDC-001`).
