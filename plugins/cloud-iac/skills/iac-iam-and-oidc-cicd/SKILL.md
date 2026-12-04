---
name: iac-iam-and-oidc-cicd
description: "Configure keyless OIDC Workload Identity Federation for GitHub Actions and Azure DevOps to Azure Entra ID, AWS IAM, and GCP Workload Identity Pools with strict repo/environment subject pinning."
---

# Keyless OIDC CI/CD Federation & Least-Privilege IAM

Eliminate long-lived `AWS_SECRET_ACCESS_KEY`, `AZURE_CREDENTIALS` client secrets, and GCP service-account JSON keys in CI/CD pipelines.

## References
- **OIDC & IAM rules (`IAC-OIDC-001`, `IAC-SEC-002`)**: [private-dns-and-rule-catalog.md](../cloud-iac-shared/references/private-dns-and-rule-catalog.md)
- **GCP Workload Identity Federation + GitHub Actions OIDC plan/apply pipeline**: [gcp-testing-scanners-and-finops.md](../iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md)
- **Forbidden IAM & primitive role anti-patterns (`Owner`, `roles/owner`, `jsonencode` `*`)**: [version-matrix-and-forbidden-patterns.md](../cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md)

---

## Critical OIDC Subject Scoping Rule (`IAC-OIDC-001`)

Never write `StringLike = { "token.actions.githubusercontent.com:sub" = "repo:my-org/*" }` - any developer or compromised workflow in *any* repository in `my-org` can assume your production Terraform role!

Always pin **both** `aud` and exact `sub`:
- **Production Apply Role**: `repo:<org>/<repo>:environment:production` (gated by GitHub Environment required reviewers).
- **Read-Only `plan` Role on PRs**: Separate read-only IAM role scoped to `repo:<org>/<repo>:pull_request`.

```hcl
data "aws_iam_policy_document" "gha_oidc_prod" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:acme-corp/platform-infra:environment:production"]
    }
  }
}
```
